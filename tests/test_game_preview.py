"""Disposable 2D scene. Set GODOT_PREVIEW_EXE to opt in to native rendering."""

import contextlib
import hashlib
import io
import json
import os
from pathlib import Path
import stat
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
import zlib

import game_preview as preview


def make_fixture(project):
    project.mkdir()
    (project / "project.godot").write_text("""config_version=5
[application]
config/name="Preview fixture"
[display]
window/size/viewport_width=320
window/size/viewport_height=180
[rendering]
renderer/rendering_method="gl_compatibility"
environment/defaults/default_clear_color=Color(0.04, 0.08, 0.14, 1)
""", encoding="utf-8")
    (project / "move.gd").write_text("""extends Polygon2D

func _process(_delta: float) -> void:
    position.x += 1
""", encoding="utf-8")
    (project / "Room.tscn").write_text("""[gd_scene load_steps=2 format=3]

[ext_resource type="Script" path="res://move.gd" id="1"]

[node name="Room" type="Node2D"]

[node name="View" type="Camera2D" parent="."]
position = Vector2(160, 90)

[node name="Sun" type="DirectionalLight2D" parent="."]
energy = 0.25

[node name="Floor" type="Polygon2D" parent="."]
polygon = PackedVector2Array(0, 110, 320, 110, 320, 180, 0, 180)
color = Color(0.1, 0.5, 0.5, 1)

[node name="Arrow" type="Polygon2D" parent="."]
polygon = PackedVector2Array(115, 78, 147, 78, 147, 68, 170, 90, 147, 112, 147, 102, 115, 102)
color = Color(0.8, 0.45, 0.1, 1)
script = ExtResource("1")
""", encoding="utf-8")


def snapshot(folder):
    return {p.relative_to(folder): (p.stat().st_mtime_ns, p.read_bytes() if p.is_file() else None)
            for p in folder.rglob("*")}


def png(width=1, height=1, pixels=b"\0\1\2\3", compressed=None):
    def chunk(kind, payload):
        return (len(payload).to_bytes(4, "big") + kind + payload
                + zlib.crc32(kind + payload).to_bytes(4, "big"))

    header = width.to_bytes(4, "big") + height.to_bytes(4, "big") + b"\x08\x02\0\0\0"
    data = zlib.compress(pixels) if compressed is None else compressed
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", header)
            + chunk(b"IDAT", data) + chunk(b"IEND", b""))


class PreviewTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix="preview test ")
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name).resolve()
        self.game = self.root / "Game"
        make_fixture(self.game)
        self.output = self.root / "Comparison"
        engine = self.root / "editor"
        engine.write_bytes(b"stub")
        self.args = ["--project", str(self.game), "--godot", str(engine), "--scene", "res://Room.tscn",
                     "--node", "View", "--property", "camera-zoom", "--value", "2",
                     "--output", str(self.output)]

    def reject(self, *extra, trusted=True):
        args = self.args + (["--trust-project"] if trusted else []) + list(extra)
        with patch.object(preview, "_render") as render, contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(preview.main(args), 1)
            render.assert_not_called()
        self.assertFalse(list(self.root.glob("godot-preview-*")))

    def test_opt_in_paths_and_numeric_bounds(self):
        self.reject(trusted=False)
        for key, value in (("--scene", "../Room.tscn"), ("--scene", "res://../Room.tscn"),
                           ("--scene", "C:/Room.tscn"), ("--scene", "Missing.tscn"),
                           ("--node", "../Other"), ("--node", "/root/Other"), ("--node", "View:zoom"),
                           ("--value", "nan"), ("--value", "inf"), ("--value", "0"),
                           ("--timeout", "nan"), ("--frame", "601")):
            with self.subTest(value=value):
                self.reject(key, value)
        self.assertFalse(self.output.exists())

    def test_external_fresh_output(self):
        before = snapshot(self.game)
        self.reject("--output", str(self.game / "new"))
        self.assertEqual(before, snapshot(self.game))
        self.output.mkdir()
        self.reject()
        self.assertEqual([], list(self.output.iterdir()))

    def test_alternate_settings_rejected_before_import(self):
        config = self.game / "project.godot"
        original = config.read_text(encoding="utf-8")
        for setting in (
            'config/custom_user_dir_name.windows="RealSaves"',
            'config/use_custom_user_dir.windows.debug=false',
            '"config/custom_user_dir_name.pc"="RealSaves"',
            r'"config/custom_user_dir_name\u002ewindows"="RealSaves"',
            'config/project_settings_override="res://redirect.cfg"',
            'config/project_settings_override.windows="res://redirect.cfg"',
            'config/custom_user_dir_name="RealSaves"\0',
        ):
            with self.subTest(setting=setting):
                config.write_text(original + "\n[application]\n" + setting + "\n", encoding="utf-8")
                before = snapshot(self.game)
                self.reject()
                self.assertEqual(before, snapshot(self.game))
        config.write_text(original, encoding="utf-8")
        for name in ("project.binary", "override.cfg", "godot.pck", "godot.exe.pck"):
            with self.subTest(name=name):
                path = self.game / name
                path.write_bytes(b'[application]\nconfig/custom_user_dir_name.windows="RealSaves"\n')
                self.reject()
                path.unlink()
        self.assertFalse(self.output.exists())

    def test_bounded_private_process_output(self):
        for payload in (b"Preview failed: secret text\nERROR: private\n", b"x" * 257):
            def noisy(command, **options):
                os.write(options["stdout"], payload)
                return subprocess.CompletedProcess(command, 0)

            with self.subTest(size=len(payload)), patch.object(preview, "MAX_LOG", 256), \
                    patch.object(subprocess, "run", noisy), contextlib.redirect_stderr(io.StringIO()) as errors:
                self.assertEqual(preview.main(self.args + ["--trust-project"]), 1)
                self.assertIn("size limit" if len(payload) > 256 else "version check failed", errors.getvalue())
                self.assertNotIn("secret", errors.getvalue())
                self.assertNotIn("private", errors.getvalue())
                self.assertFalse(self.output.exists())

    def test_copy_limits_and_skips(self):
        for name in ("MAX_ENTRIES", "MAX_BYTES", "MAX_DEPTH"):
            with self.subTest(name=name), patch.object(preview, name, 0):
                (self.game / "folder").mkdir(exist_ok=True)
                self.reject()
        for folder in (".godot", ".git", ".gamedev"):
            (self.game / folder).mkdir()
            (self.game / folder / "old").write_bytes(b"old")
        preview._copy_project(self.game, self.output)
        self.assertEqual({p.name for p in self.output.iterdir()},
                         {"Room.tscn", "move.gd", "project.godot", "folder"})

    def test_hard_link(self):
        outside = self.root / "outside"
        outside.write_bytes(b"outside")
        (self.game / "linked").hardlink_to(outside)
        self.reject()

    def test_symlink(self):
        try:
            (self.game / "outside").symlink_to(self.root, target_is_directory=True)
        except OSError:
            self.skipTest("Creating symlinks is unavailable")
        self.reject()
        (self.game / "outside").unlink()
        (self.root / "alias").symlink_to(self.game, target_is_directory=True)
        self.reject("--project", str(self.root / "alias"))
        self.reject("--output", str(self.root / "alias" / "new"))

    def test_reparse_point(self):
        with patch.object(Path, "lstat") as lstat:
            lstat.return_value.st_file_attributes = stat.FILE_ATTRIBUTE_REPARSE_POINT
            lstat.return_value.st_mode = stat.S_IFDIR
            with self.assertRaisesRegex(ValueError, "reparse"):
                preview._plain(self.game)

    def test_timeout_cleanup(self):
        before = snapshot(self.game)
        with patch.object(subprocess, "run", side_effect=subprocess.TimeoutExpired("godot", 1)), \
                contextlib.redirect_stderr(io.StringIO()) as errors:
            self.assertEqual(preview.main(self.args + ["--trust-project"]), 1)
        self.assertIn("timed out", errors.getvalue())
        self.assertFalse(self.output.exists())
        self.assertFalse(list(self.root.glob("godot-preview-*")))
        self.assertEqual(before, snapshot(self.game))

    def check_invalid_result(self, reason, changes=None, variant=None):
        def incomplete(work, godot, request, timeout, saves):
            report = dict(godot="4.8-stable (official)", node_type="Camera2D", property_name="zoom",
                          before=[1, 1], after=[2, 2], restored=True, process_frame=8, physics_frame=9,
                          width=1, height=1)
            report.update(changes or {})
            (work / "report.json").write_text(json.dumps(report), encoding="utf-8")
            (work / "baseline.png").write_bytes(png())
            (work / "variant.png").write_bytes(png() if variant is None else variant)

        with patch.object(preview, "_render", incomplete), contextlib.redirect_stderr(io.StringIO()) as errors:
            self.assertEqual(preview.main(self.args + ["--trust-project"]), 1)
        self.assertIn(reason, errors.getvalue())
        self.assertFalse(self.output.exists())

    def test_bad_metadata_is_not_published(self):
        with self.assertRaisesRegex(ValueError, "metadata"):
            preview._validate_report({"restored": True}, {"property": "camera-zoom", "value": 2})
        self.check_invalid_result("restoration", {"restored": 1})
        for changes in ({"width": 0}, {"height": True}, {"physics_frame": -1}, {"process_frame": 1.5},
                        {"after": [2, 3]}, {"before": [float("nan"), 1]}, {"before": True},
                        {"node_type": "PointLight2D"}, {"property_name": "energy"}, {"godot": "3.5"},
                        {"extra": "private"}):
            with self.subTest(changes=changes):
                self.check_invalid_result("metadata", changes)

    def test_corrupt_png_is_not_published(self):
        genuine = png()
        preview._validate_png(genuine, 1, 1)
        private = b"tEXtAuthor\0private"
        chunk = (len(private) - 4).to_bytes(4, "big") + private + zlib.crc32(private).to_bytes(4, "big")
        self.check_invalid_result("PNG", variant=genuine[:33] + chunk + genuine[33:])
        preview._validate_png(png(1024, 512, bytes(3073 * 512)), 1024, 512)
        for bad in (b"bad", b"\x89PNG\r\n\x1a\nIEND\xaeB\x60\x82", genuine[:-1], genuine + b"tail",
                    genuine[:30] + bytes([genuine[30] ^ 1]) + genuine[31:],
                    png(2, 1, bytes(7)), png(1, 2, bytes(8)), png(pixels=b"\0"),
                    png(pixels=b"\5\1\2\3"), png(compressed=b"bad"), png(pixels=bytes(5000))):
            with self.subTest(size=len(bad)):
                self.check_invalid_result("PNG", variant=bad)

    @unittest.skipUnless(os.environ.get("GODOT_PREVIEW_EXE"), "Set GODOT_PREVIEW_EXE to render")
    def test_native_render_callbacks_rejected(self):
        args = [sys.executable, "-I", preview.__file__, *self.args, "--trust-project",
                "--godot", os.environ["GODOT_PREVIEW_EXE"]]
        for draw, action in ((9, "camera.zoom = Vector2(3, 3)"), (10, "camera.zoom = Vector2(3, 3)"),
                             (10, "get_tree().current_scene = null"), (9, 'camera.name = "Changed"'),
                             (10, "camera.free()")):
            with self.subTest(draw=draw, action=action):
                marker = self.root / "restoration.txt"
                (self.game / "move.gd").write_text(f"""extends Polygon2D

var draws := 0
var changed := false
@onready var camera: Camera2D = get_node("../View")

func _ready() -> void:
    RenderingServer.frame_post_draw.connect(_after_draw)

func _after_draw() -> void:
    draws += 1
    if draws == {draw}:
        changed = true
        {action}

func _exit_tree() -> void:
    if changed:
        var file := FileAccess.open({json.dumps(marker.as_posix())}, FileAccess.WRITE)
        file.store_string(str(camera.zoom == Vector2.ONE) if is_instance_valid(camera) else "deleted")
        file.close()
""", encoding="utf-8")
                before = snapshot(self.game)
                result = subprocess.run(args, capture_output=True, text=True, timeout=90)
                self.assertEqual(result.returncode, 1, result.stdout)
                self.assertIn("capture failed", result.stderr)
                self.assertFalse(self.output.exists())
                self.assertEqual(before, snapshot(self.game))
                expected = "deleted" if action == "camera.free()" else "true"
                self.assertEqual(marker.read_text(encoding="utf-8"), expected)
                marker.unlink()

    @unittest.skipUnless(os.environ.get("GODOT_PREVIEW_EXE"), "Set GODOT_PREVIEW_EXE to render")
    def test_native(self):
        # Record whether editor import and runtime autoload each see the isolated marker.
        with (self.game / "project.godot").open("a") as config:
            config.write('\n[autoload]\nCheckSave="*res://save.gd"\n'
                         '[editor_plugins]\nenabled=PackedStringArray("res://addons/check/plugin.cfg")\n')
        addon = self.game / "addons/check"
        addon.mkdir(parents=True)
        (addon / "plugin.cfg").write_text('[plugin]\nname="Check"\ndescription="Check saves"\n'
                                          'author="Test"\nversion="1"\nscript="plugin.gd"\n')
        for path, base, phase in ((addon / "plugin.gd", "@tool\nextends EditorPlugin", "import"),
                                  (self.game / "save.gd", "extends Node", "autoload")):
            marker = json.dumps((self.root / phase).as_posix())
            path.write_text(f"""{base}
func _enter_tree() -> void:
    var record := FileAccess.open({marker}, FileAccess.WRITE)
    record.store_string(str(FileAccess.file_exists("user://.preview-marker")))
    record.close()
""", encoding="utf-8")
        before = snapshot(self.game)
        args = [sys.executable, "-I", preview.__file__, *self.args, "--trust-project",
                "--godot", os.environ["GODOT_PREVIEW_EXE"]]
        baselines = set()
        for node, prop, value, old, new in (
            ("View", "camera-zoom", "2", [1, 1], [2, 2]),
            ("Sun", "light-energy", "0", 0.25, 0),
            ("View", "camera-zoom", "1", [1, 1], [1, 1]),
        ):
            out = self.root / (node + value)
            result = subprocess.run([*args, "--node", node, "--property", prop, "--value", value,
                                     "--output", str(out)], capture_output=True, text=True, timeout=90)
            self.assertEqual(result.returncode, 0, result.stderr)
            report = json.loads((out / "metadata.json").read_text(encoding="utf-8"))
            self.assertEqual(report, json.loads(result.stdout))
            self.assertEqual((report["before"], report["after"]), (old, new))
            self.assertTrue(report["restored"])
            self.assertEqual(report["changed"], old != new)
            self.assertEqual((report["width"], report["height"]), (320, 180))
            self.assertEqual(set(report["sha256"]), {"baseline.png", "variant.png"})
            for name, digest in report["sha256"].items():
                self.assertEqual(digest, hashlib.sha256((out / name).read_bytes()).hexdigest())
            baselines.add(report["sha256"]["baseline.png"])
            self.assertEqual(before, snapshot(self.game))
            self.assertFalse(list(self.root.glob("godot-preview-*")))
        self.assertEqual(len(baselines), 1)
        for phase in ("import", "autoload"):
            self.assertEqual((self.root / phase).read_text(), "true")
        result = subprocess.run([*args, "--node", "Floor"], capture_output=True, text=True, timeout=90)
        self.assertEqual(result.returncode, 1)
        self.assertIn("Camera2D", result.stderr)
        self.assertFalse(self.output.exists())
        self.assertEqual(before, snapshot(self.game))
        self.assertFalse(list(self.root.glob("godot-preview-*")))
