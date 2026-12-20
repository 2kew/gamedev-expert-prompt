#!/usr/bin/env python3
"""Render a saved Godot scene twice at one simulation frame. Trusted local projects only."""

import argparse
import hashlib
import json
import math
import os
from pathlib import Path
import re
import stat
import subprocess
import sys
import tempfile
import threading
import time
import zlib


MAX_ENTRIES = 20_000
MAX_DEPTH = 32
MAX_BYTES = 512 * 1024 * 1024
MAX_IMAGE = 64 * 1024 * 1024
MAX_LOG = 1024 * 1024
SKIP = {".git", ".godot", ".gamedev", ".hg", ".svn"}


def _plain(path):
    info = path.lstat()
    if (getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
            or not (stat.S_ISDIR(info.st_mode)
                    or stat.S_ISREG(info.st_mode) and info.st_nlink == 1)):
        raise ValueError("Links, reparse points and special files are unsupported.")
    return info


def _local(path, fresh=False):
    path = Path(os.path.abspath(path))
    if os.name == "nt" and (path.drive.startswith("\\\\") or ":" in str(path)[2:]):
        raise ValueError("Choose a local path without alternate streams.")
    for parent in reversed(path.parents):
        _plain(parent)
    if fresh:
        if not path.name or os.path.lexists(path):
            raise ValueError("Choose a new output directory under an existing folder.")
        return path.parent.resolve(strict=True) / path.name
    _plain(path)
    return path.resolve(strict=True)


def _copy_file(source, dest, remaining):
    info = _plain(source)
    if not stat.S_ISREG(info.st_mode) or info.st_size > remaining:
        raise ValueError("Expected a regular file within the copy limit.")
    with source.open("rb") as reader, dest.open("xb") as writer:
        if not os.path.samestat(info, os.fstat(reader.fileno())):
            raise ValueError("File changed during copy.")
        while chunk := reader.read(min(1024 * 1024, remaining + 1)):
            remaining -= len(chunk)
            if remaining < 0:
                raise ValueError("Copy limit exceeded.")
            writer.write(chunk)
    return remaining


def _copy_project(source, dest):
    pending = [(source, dest, 0)]
    remaining, entries = MAX_BYTES, MAX_ENTRIES
    while pending:
        folder, copy, depth = pending.pop()
        if depth > MAX_DEPTH:
            raise ValueError("Project exceeds the directory depth limit.")
        _plain(folder)
        copy.mkdir()
        with os.scandir(folder) as children:
            for child in children:
                entries -= 1
                if entries < 0:
                    raise ValueError("Project exceeds the entry limit.")
                path = Path(child.path)
                info = _plain(path)
                if path.name.lower() in SKIP:
                    continue
                if stat.S_ISDIR(info.st_mode):
                    pending.append((path, copy / path.name, depth + 1))
                else:
                    remaining = _copy_file(path, copy / path.name, remaining)


def _request(args):
    scene = args.scene.removeprefix("res://")
    if (not scene.endswith((".tscn", ".scn")) or any(c in scene for c in ":\\\0")
            or any(part in ("", ".", "..") or part.endswith((" ", "."))
                   for part in scene.split("/"))):
        raise ValueError("Choose a project-relative .tscn or .scn scene using forward slashes.")
    if args.node != "." and any(not re.fullmatch(r'[^.:\\%@"/\x00-\x1f]+', part)
                                for part in args.node.split("/")):
        raise ValueError("Choose a simple node path relative to the scene root.")
    low, high = (0.01, 100) if args.property == "camera-zoom" else (0, 1000)
    if not low <= args.value <= high:
        raise ValueError(f"Value must be between {low} and {high}.")
    if not 1 <= args.frame <= 600 or not 0 < args.timeout <= 300:
        raise ValueError("Choose frame 1-600 and a positive timeout up to 300 seconds.")
    return {"scene": "res://" + scene, "node": args.node, "property": args.property,
            "value": args.value, "frame": args.frame}


def _run(engine, work, deadline, phase, *options):
    remaining = deadline - time.monotonic()
    if remaining <= 0:
        raise ValueError(f"Godot timed out before {phase}.")
    # Keep the version and ERROR checks without spooling arbitrary project output.
    reader, writer = os.pipe()
    output = []

    def drain():
        try:
            with os.fdopen(reader, "rb") as stream:
                output.append(stream.read(MAX_LOG + 1))
        except OSError:
            pass  # A broken pipe is a failed check.

    thread = threading.Thread(target=drain, daemon=True)
    thread.start()
    try:
        result = subprocess.run(
            [str(engine), *options], cwd=work, stdin=subprocess.DEVNULL,
            stdout=writer, stderr=subprocess.STDOUT, timeout=remaining,
            env={**os.environ, "XDG_DATA_HOME": str(work)},
        )
    except subprocess.TimeoutExpired:
        raise ValueError(f"Godot timed out during {phase}.") from None
    finally:
        os.close(writer)
    thread.join(max(0, deadline - time.monotonic()))
    if thread.is_alive() or not output or len(output[0]) > MAX_LOG:
        raise ValueError(f"Godot {phase} output exceeded its time or size limit.")
    if result.returncode or b"ERROR:" in output[0]:
        raise ValueError(f"Godot {phase} failed. Check the scene, active Camera2D or light, and editor version.")
    return output[0]


def _save_parent(source, work):
    if os.name == "nt":
        folder = _local(os.environ.get("APPDATA") or Path.home() / "AppData/Roaming")
    elif sys.platform == "darwin":
        folder = _local(Path.home() / "Library/Application Support")
    else:
        folder = work  # XDG_DATA_HOME for the Godot processes
    if folder.is_relative_to(source):
        raise ValueError("Godot user data must be outside the project.")
    return folder


def _check_settings(game):
    # Alternate configs can take precedence even before our scene driver runs.
    if any((game / name).exists() for name in ("project.binary", "override.cfg", "godot.pck", "godot.exe.pck")):
        raise ValueError("Alternate Godot settings or startup packs are unsupported.")
    config = _read(game / "project.godot", 4 * 1024 * 1024).decode("utf-8-sig")
    # Fail closed on ambiguous keys, including quoted and escaped feature tags.
    compact = re.sub(r'\s+', '', config).lower()
    if ("\0" in config or re.search(r'\\(?:[uU][0-9a-fA-F]{4}|[^\\"\n]*"\s*=)', config)
            or "project_settings_override" in compact
            or re.search(r"(?:use_custom_user_dir|custom_user_dir_name|enable_file_logging)\.", compact)):
        raise ValueError("Unsupported Godot settings override or ambiguous project settings.")


def _render(work, godot, request, timeout, saves):
    # Portable mode isolates editor data. user:// needs its own setting, including at import.
    settings = ('\n[application]\nconfig/use_custom_user_dir=true\n'
                f'config/custom_user_dir_name="{saves.name}"\n'
                '[debug]\nfile_logging/enable_file_logging=false\n'
                'file_logging/enable_file_logging.pc=false\n')
    config = work / "game" / "project.godot"
    with config.open("a", encoding="utf-8") as handle:
        handle.write(settings)
    (saves / ".preview-marker").touch()
    engine = work / ("godot.exe" if os.name == "nt" else "godot")
    _copy_file(godot, engine, MAX_BYTES)
    engine.chmod(0o700)
    (work / "_sc_").touch()
    (work / "request.json").write_text(json.dumps(request), encoding="utf-8")
    driver = work / "game_preview.gd"
    _copy_file(Path(__file__).with_suffix(".gd"), driver, 64 * 1024)
    deadline = time.monotonic() + timeout
    version = _run(engine, work, deadline, "version check", "--version")
    if not version.strip().startswith(b"4."):
        raise ValueError("Choose a standalone Godot 4 editor executable.")
    common = ["--path", (work / "game").as_posix(), "--disable-crash-handler"]
    _run(engine, work, deadline, "import", *common, "--headless", "--import")
    _run(engine, work, deadline, "capture", *common, "--audio-driver", "Dummy",
         "--windowed", "--fixed-fps", "60", "--script", driver.as_posix(), "--", work.as_posix())


def _read(path, limit):
    if not stat.S_ISREG(_plain(path).st_mode):
        raise ValueError("Invalid preview result.")
    with path.open("rb") as handle:
        data = handle.read(limit + 1)
    if len(data) > limit:
        raise ValueError("Preview result exceeds size limit.")
    return data


def _validate_report(report, request):
    fields = {"godot", "node_type", "property_name", "before", "after", "restored",
              "process_frame", "physics_frame", "width", "height"}
    if not isinstance(report, dict) or report.get("restored") is not True:
        raise ValueError("Missing confirmation of property restoration.")
    if (set(report) != fields or not isinstance(report["godot"], str)
            or not re.fullmatch(r"4\.\d+[\w.()+ -]{0,100}", report["godot"], re.ASCII)
            or any(type(report[k]) is not int or not 0 <= report[k] < 2**64
                   for k in ("process_frame", "physics_frame"))
            or any(type(report[k]) is not int or not 1 <= report[k] <= 16384
                   for k in ("width", "height"))):
        raise ValueError("Invalid preview metadata.")

    def finite(value):
        return type(value) in (int, float) and -sys.float_info.max <= value <= sys.float_info.max

    def applied(value):
        return finite(value) and math.isclose(value, request["value"], rel_tol=1e-6)

    node, key = report["node_type"], report["property_name"]
    before, after = report["before"], report["after"]
    if request["property"] == "camera-zoom":
        valid = (node == "Camera2D" and key == "zoom"
                 and isinstance(before, list) and len(before) == 2 and all(map(finite, before))
                 and isinstance(after, list) and len(after) == 2 and all(map(applied, after)))
    else:
        valid = (finite(before) and applied(after) and (
            key == "energy" and node in ("Light2D", "PointLight2D", "DirectionalLight2D")
            or key == "light_energy" and node in ("Light3D", "DirectionalLight3D", "OmniLight3D", "SpotLight3D")))
    if not valid:
        raise ValueError("Preview metadata does not match the requested property.")


def _validate_png(data, width, height):
    # Godot viewport PNGs are non-interlaced 8-bit RGB or RGBA.
    invalid = ValueError("Missing or invalid PNG.")
    if not data.startswith(b"\x89PNG\r\n\x1a\n"):
        raise invalid
    pos, stride, decoded = 8, 0, 0
    image_started = False
    stream = zlib.decompressobj()
    while pos + 12 <= len(data):
        length = int.from_bytes(data[pos:pos + 4], "big")
        kind = data[pos + 4:pos + 8]
        end = pos + 8 + length
        if (end + 4 > len(data) or not kind.isalpha()
                or zlib.crc32(memoryview(data)[pos + 4:end]) != int.from_bytes(data[end:end + 4], "big")):
            raise invalid
        chunk = memoryview(data)[pos + 8:end]
        if pos == 8:
            if (kind != b"IHDR" or length != 13
                    or int.from_bytes(chunk[:4], "big") != width or int.from_bytes(chunk[4:8], "big") != height
                    or chunk[8:] not in (b"\x08\x02\0\0\0", b"\x08\x06\0\0\0")):
                raise invalid
            stride = 1 + width * (3 if chunk[9] == 2 else 4)
            if stride * height > 256 * 1024 * 1024:
                raise invalid
        elif kind == b"IDAT":
            image_started = True
            # Bound both inflated bytes and unconsumed_tail, even for corrupt files.
            for offset in range(0, length, 65536):
                piece = chunk[offset:offset + 65536]
                while piece:
                    try:
                        raw = stream.decompress(piece, 1024 * 1024)
                    except zlib.error:
                        raise invalid from None
                    if (decoded + len(raw) > stride * height or stream.unused_data
                            or any(f > 4 for f in raw[-decoded % stride::stride])):
                        raise invalid
                    decoded += len(raw)
                    piece = stream.unconsumed_tail
        elif kind == b"IEND":
            if length == 0 and end + 4 == len(data) and stream.eof and decoded == stride * height:
                return
            raise invalid
        elif image_started or {b"gAMA": 4, b"cHRM": 32, b"sRGB": 1, b"pHYs": 9}.get(kind) != length:
            raise invalid  # Do not propagate text, EXIF or arbitrary private chunks.
        pos = end + 4
    raise invalid


def _preview(args):
    if not args.trust_project:
        raise ValueError("This executes project code. Pass --trust-project only for trusted projects.")
    request = _request(args)
    source = _local(args.project)
    godot = _local(args.godot)
    output = _local(args.output, fresh=True)
    if output.is_relative_to(source):
        raise ValueError("Output must be outside the source project.")
    if not stat.S_ISREG(_plain(source / "project.godot").st_mode):
        raise ValueError("Missing project.godot.")
    with tempfile.TemporaryDirectory(prefix="godot-preview-", dir=output.parent) as temp:
        work = Path(temp)
        game = work / "game"
        _copy_project(source, game)
        _check_settings(game)
        if not (game / request["scene"][6:]).is_file():
            raise ValueError("Scene missing from the copied project.")
        with tempfile.TemporaryDirectory(prefix="godot-preview-", dir=_save_parent(source, work)) as saves:
            _render(work, godot, request, args.timeout, Path(saves))
        report = json.loads(_read(work / "report.json", 16 * 1024))
        _validate_report(report, request)
        images = {}
        for name in ("baseline.png", "variant.png"):
            data = _read(work / name, MAX_IMAGE)
            _validate_png(data, report["width"], report["height"])
            images[name] = data
        report.update(request, fixed_fps=60, changed=images["baseline.png"] != images["variant.png"],
                      sha256={name: hashlib.sha256(data).hexdigest() for name, data in images.items()})
        metadata = json.dumps(report, indent=2, allow_nan=False) + "\n"
    output.mkdir(mode=0o700)
    for name, data in images.items():
        with (output / name).open("xb") as handle:
            handle.write(data)
    with (output / "metadata.json").open("x", encoding="utf-8") as handle:
        handle.write(metadata)
    return metadata


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--trust-project", action="store_true",
                        help="Allow imports and code execution with your permissions. No sandbox.")
    parser.add_argument("--godot", required=True, help="Standalone Godot 4 editor executable")
    parser.add_argument("--project", required=True, help="Folder containing project.godot")
    parser.add_argument("--scene", required=True, help="Saved scene, e.g. res://rooms/Start.tscn")
    parser.add_argument("--node", required=True, help="Path from the scene root, or . for the root")
    parser.add_argument("--property", choices=("camera-zoom", "light-energy"), required=True)
    parser.add_argument("--value", required=True, type=float, help="Absolute replacement value")
    parser.add_argument("--output", required=True, help="New folder outside the project")
    parser.add_argument("--frame", type=int, default=8, help="Warm-up draws at 60 fps (default 8)")
    parser.add_argument("--timeout", type=float, default=60, help="Total Godot seconds (default 60)")
    args = parser.parse_args(argv)
    try:
        print(_preview(args), end="")
    except (OSError, UnicodeError, RecursionError, json.JSONDecodeError):
        print("Preview failed: Check local files, permissions and preview results.", file=sys.stderr)
        return 1
    except ValueError as exc:
        print(f"Preview failed: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
