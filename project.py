#!/usr/bin/env python3
"""Find local project markers and gameplay integration leads without running the game."""

import argparse
import json
import os
import re
import stat
import sys
from pathlib import Path


MAX_ENTRIES = 20_000
MAX_DEPTH = 12
MAX_FILES = 512
MAX_BYTES = 8 * 1024 * 1024
MAX_FILE_BYTES = 256 * 1024
MAX_EVIDENCE = 60

SKIP = {
    "bin", "binaries", "build", "builds", "cache", "coverage", "deriveddatacache",
    "dist", "export", "exports", "generated", "intermediate", "library", "logs",
    "node_modules", "obj", "packages", "saved", "temp", "thirdparty", "third_party",
    "usersettings", "vendor", "__pycache__", "game-dev-translator",
}
SENSITIVE = re.compile(
    r"secret|password|passwd|credential|token|private.?key|api.?key|keystore|"
    r"^(?:keys?|auth|env)(?:[._-]|$)", re.I
)
SCRIPTS = {".cs", ".gd", ".cpp", ".h", ".hpp"}
SCENES = {".tscn", ".tres", ".prefab", ".unity", ".controller"}
VERSION = {
    "unity": re.compile(r"^\s*m_EditorVersion:\s*([0-9]{1,4}\.\d{1,3}\.\d{1,4}[abfp]\d{1,3})\s*$"),
    "godot": re.compile(r'^\s*config/features\s*=\s*PackedStringArray\(\s*"(\d{1,2}\.\d{1,3})"'),
    "unreal": re.compile(r'"EngineAssociation"\s*:\s*"(\d{1,2}\.\d{1,3}(?:\.\d{1,3})?)"'),
}

# Only emit these fixed labels. Never copy a matched identifier or source line.
SIGNALS = {
    "rendering": ("WorldEnvironment", "volumetric_fog_enabled", "glow_enabled",
                  "VolumeProfile", "PostProcessVolume", "ExponentialHeightFog", "Bloom"),
    "audio": ("AudioStreamPlayer", "AudioSource", "AudioMixer", "AudioComponent", "AudioBusLayout"),
    "controller": (
        "CharacterController", "Rigidbody", "Rigidbody2D", "CharacterBody2D",
        "CharacterBody3D", "KinematicBody", "KinematicBody2D", "move_and_slide",
        "ACharacter", "UCharacterMovementComponent", "GetCharacterMovement",
        "PlayerController", "PlayerMovement",
    ),
    "animation": (
        "Animator", "AnimatorController", "AnimationTree", "AnimationPlayer",
        "UAnimInstance", "UAnimMontage", "PlayAnimMontage",
    ),
    "root-motion": (
        "applyRootMotion", "OnAnimatorMove", "deltaPosition", "root_motion_track",
        "get_root_motion_position", "get_root_motion_rotation", "RootMotionMode",
        "ERootMotionMode", "HasAnimRootMotion", "RootMotion",
    ),
}
MECHANICS = {
    "jump-buffering": ("jumpbuffer", "bufferedjump", "bufferjump"),
    "input-buffering": ("inputbuffer",),
    "coyote-time": ("coyote",),
    "wall-jump": ("walljump",),
    "double-jump": ("doublejump",),
    "ground-detection": ("isgrounded", "isonfloor", "groundcheck", "ismovingonground"),
    "landing-recovery": ("landingrecovery", "landingbrak", "landingslow"),
    "deceleration": ("deceleration", "brakingdeceleration"),
    "air-control": ("aircontrol",),
    "apex-gravity": ("apexgravity", "apexhang"),
    "hitstop": ("hitstop", "hitpause"),
    "camera-shake": ("camerashake",),
}
IDENTIFIERS = {
    label.lower().replace("_", ""): (kind, label)
    for kind, labels in SIGNALS.items() for label in labels
}
WORD = re.compile(r"[a-zA-Z_][a-zA-Z_0-9]*")
MECHANIC_PREFIXES = tuple(prefix for starts in MECHANICS.values() for prefix in starts)


def _linked(info):
    return stat.S_ISLNK(info.st_mode) or bool(
        getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
    ) or (stat.S_ISREG(info.st_mode) and info.st_nlink > 1)


def _plain_directory(folder):
    for part in (*reversed(folder.parents), folder):
        info = part.lstat()
        if _linked(info) or not stat.S_ISDIR(info.st_mode):
            return False
    return True


def _root(path):
    try:
        root = Path(os.path.abspath(path))
        if os.name == "nt" and root.drive.startswith("\\\\"):
            raise ValueError("Choose a local project directory.")
        if not _plain_directory(root):
            raise ValueError("Choose a project directory without symlinks or reparse points.")
        return root
    except OSError:
        raise ValueError("Cannot access project directory.") from None


def _marker(relative):
    if relative == "ProjectSettings/ProjectVersion.txt":
        return "unity"
    if relative == "project.godot":
        return "godot"
    if "/" not in relative and relative.lower().endswith(".uproject"):
        return "unreal"
    return None


def _candidates(root, warnings):
    """Collect bounded paths first so root markers take priority over source files."""
    pending = [(root, 0)]
    remaining = MAX_ENTRIES
    while pending:
        folder, depth = pending.pop()
        children = []
        try:
            if not _plain_directory(folder):
                warnings.add("Skipped changed or linked directories.")
                continue
            with os.scandir(folder) as entries:
                for entry in entries:
                    if not remaining:
                        warnings.add("Entry limit reached. Some directories were not checked.")
                        return
                    remaining -= 1
                    name = entry.name.lower()
                    if name.startswith(".") or name in SKIP or SENSITIVE.search(name):
                        continue
                    if not name.isprintable() or name.endswith((".g.cs", ".generated.cs", ".generated.h", ".gen.cpp")):
                        continue
                    path = Path(entry.path)
                    try:
                        # DirEntry.stat() may omit hard-link counts on Windows.
                        info = path.lstat()
                    except OSError:
                        warnings.add("Some entries could not be checked.")
                        continue
                    if _linked(info):
                        warnings.add("Skipped symlinks, hard links or reparse points.")
                    elif stat.S_ISDIR(info.st_mode):
                        if depth >= MAX_DEPTH:
                            warnings.add("Directory depth limit reached.")
                        else:
                            children.append((path, depth + 1))
                    elif stat.S_ISREG(info.st_mode):
                        relative = path.relative_to(root).as_posix()
                        if _marker(relative) or path.suffix.lower() in SCRIPTS | SCENES:
                            yield relative
        except OSError:
            if folder == root:
                raise ValueError("Cannot read project directory.") from None
            warnings.add("Some directories could not be read.")
        # Check Unity's marker before walking a potentially large Assets tree.
        children.sort(key=lambda item: (item[0].name != "ProjectSettings", item[0]), reverse=True)
        pending.extend(children)


def _hints(text):
    seen = set()
    for line, raw in enumerate(text.splitlines(), 1):
        if raw.lstrip().startswith(("#", "//", "/*", "*", ";")):
            continue
        for match in WORD.finditer(raw.partition("//")[0].partition("#")[0]):
            key = match.group().lower().removeprefix("m_").replace("_", "")
            if key in IDENTIFIERS:
                kind, detail = IDENTIFIERS[key]
            elif key.startswith(MECHANIC_PREFIXES):
                detail = next(term for term, starts in MECHANICS.items() if key.startswith(starts))
                kind = "mechanic"
            else:
                continue
            if detail not in seen:
                seen.add(detail)
                yield kind, line, detail


def _guidance(kinds):
    steps = [
        "Trace the active player object's movement update and identify who writes velocity."
        if "controller" in kinds else
        "Locate the active player controller in the editor or scene before choosing an integration point."
    ]
    if kinds & {"root-motion", "animation"}:
        steps.append("Check whether the active clip moves the player. Avoid applying the same displacement or braking twice.")
    if "mechanic" in kinds:
        steps.append("Follow the matching rule through its trigger, exceptions and reset before adding another implementation.")
    steps.extend(media_guidance(kinds))
    steps.append("Playtest the requested behavior and a nearby case that should stay unchanged.")
    return steps


def media_guidance(kinds):
    steps = []
    if "rendering" in kinds:
        steps.append("Check the active scene's lighting and post-processing settings. Toggle one effect at a time and compare frame time on the target device.")
    if "audio" in kinds:
        steps.append("Trace the playing sound to its mixer bus. Compare the same scene with the bus effect bypassed.")
    return steps


def inspect_project(path: str | Path) -> dict:
    """Return JSON-ready static leads for one game root. Invalid roots raise ValueError."""
    root = _root(path)
    warnings = set()
    files = sorted(_candidates(root, warnings), key=lambda p: (not _marker(p), Path(p).suffix.lower() in SCENES, p))
    markers = [p for p in files if _marker(p)]
    engine = "unknown"
    version = None
    if not markers:
        warnings.add("No supported project marker found at this root. Verify the project folder and engine.")
    elif len(markers) > 1:
        warnings.add("Multiple project markers found. Confirm which project to inspect.")
    evidence = []
    scanned = 0
    remaining = MAX_BYTES
    counts = {}
    for relative in files:
        if scanned >= MAX_FILES or not remaining:
            warnings.add("File or byte limit reached. Some files were not checked.")
            break
        if len(evidence) >= MAX_EVIDENCE:
            warnings.add("Evidence limit reached. Additional matches may exist.")
            break
        file = root / relative
        try:
            if not _plain_directory(file.parent):
                warnings.add("Skipped files under changed or linked directories.")
                continue
            info = file.lstat()
            if _linked(info) or not stat.S_ISREG(info.st_mode):
                warnings.add("Skipped changed or linked files.")
                continue
            marker = _marker(relative)
            if marker:
                evidence.append({"kind": "engine", "path": relative, "line": 1, "detail": marker})
                if len(markers) == 1:
                    engine = marker
            size = min(remaining, MAX_FILE_BYTES)
            if info.st_size > size:
                warnings.add("Skipped files too large for the remaining scan budget.")
                continue
            with file.open("rb") as stream:
                data = stream.read(size)
            scanned += 1
            remaining -= len(data)
            if b"\0" in data:
                warnings.add("Skipped binary content.")
                continue
            text = data.decode("utf-8-sig")
        except (OSError, UnicodeError):
            warnings.add("Skipped unreadable or non-UTF-8 files.")
            continue
        if marker:
            if engine == marker:
                for number, line in enumerate(text.splitlines(), 1):
                    found = VERSION[marker].search(line)
                    if found:
                        version = found.group(1)
                        evidence.append({"kind": "version", "path": relative, "line": number, "detail": version})
                        break
            continue
        for kind, number, detail in _hints(text):
            if len(evidence) >= MAX_EVIDENCE:
                warnings.add("Evidence limit reached. Additional matches may exist.")
                break
            counts[detail] = counts.get(detail, 0) + 1
            if counts[detail] <= 3:
                item = {"kind": kind, "path": relative, "line": number, "detail": detail}
                if kind == "mechanic":
                    item["term_id"] = detail
                evidence.append(item)

    if engine != "unknown" and version is None:
        warnings.add("No recognized engine version. Verify it in the editor.")
    if engine == "godot" and version:
        warnings.add("The Godot feature version may differ from the installed editor version.")
    warnings.add("Static matches are leads only. Missing matches do not rule out a behavior or a binary asset.")
    return {
        "engine": engine, "version": version, "files_scanned": scanned,
        "evidence": evidence, "warnings": sorted(warnings),
        "guidance": _guidance({item["kind"] for item in evidence}),
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path", help="local game project root")
    parser.add_argument("--json", action="store_true", help="print machine-readable output")
    args = parser.parse_args(argv)
    try:
        result = inspect_project(args.path)
    except ValueError as error:
        print(f"Project scan failed. {error}", file=sys.stderr)
        return 1
    if args.json:
        print(json.dumps(result, indent=2))
    else:
        print(f"{result['engine']} {result['version'] or '(version unknown)'} | {result['files_scanned']} files scanned")
        for item in result["evidence"]:
            print("{path}:{line}  {kind}  {detail}".format(**item))
        for warning in result["warnings"]:
            print(f"Warning: {warning}")
        for step in result["guidance"]:
            print(f"- {step}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
