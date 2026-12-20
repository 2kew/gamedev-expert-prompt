"""Exercise project inspection on disposable game roots."""

import contextlib
import io
import json
import stat
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import project


class ProjectTests(unittest.TestCase):
    def test_parent_step_does_not_hide_an_unsafe_directory(self):
        original = project._plain_directory
        def check(folder):
            return folder.name != "redirect" and original(folder)
        with patch.object(project, "_plain_directory", side_effect=check), self.assertRaises(ValueError):
            project.inspect_project(self.root / "redirect" / "..")

    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name).resolve() / "Game"
        self.root.mkdir()

    def write(self, relative, text):
        path = self.root / relative
        path.parent.mkdir(exist_ok=True, parents=True)
        path.write_text(text, encoding="utf-8")
        return path

    def test_threejs_dependencies_and_scan_limits(self):
        self.write("package.json", '{"devDependencies":{"three":"^0.180.0"},"scripts":{"start":"PRIVATE"}}')
        self.write("src/game.tsx", "new THREE.PerspectiveCamera()\nnew THREE.AnimationMixer(PRIVATE)")
        for path in ("node_modules/a.js", "target/a.rs", "secrets/a.ts", "lib.min.js", "a.d.ts"):
            self.write(path, "CharacterController")
        scan = project.inspect_project(self.root)
        self.assertEqual(("threejs", None, 2), (scan["engine"], scan["version"], scan["files_scanned"]))
        self.assertEqual(["threejs", "PerspectiveCamera", "AnimationMixer"], [e["detail"] for e in scan["evidence"]])
        self.assertNotIn("PRIVATE", json.dumps(scan))
        self.assertNotIn("0.180", json.dumps(scan))
        with patch.object(project, "MAX_FILES", 1):
            self.assertEqual("threejs", project.inspect_project(self.root)["engine"])
        with patch.object(project, "MAX_FILE_BYTES", 10):
            self.assertEqual("unknown", project.inspect_project(self.root)["engine"])
        self.write("project.godot", 'config/features=PackedStringArray("4.2")')
        mixed = project.inspect_project(self.root)
        self.assertEqual(("unknown", None), (mixed["engine"], mixed["version"]))
        self.assertEqual(["threejs", "godot"], [e["detail"] for e in mixed["evidence"] if e["kind"] == "engine"])

    @unittest.skipIf(project.tomllib is None, "TOML parsing requires Python 3.11")
    def test_bevy_dependency_forms(self):
        self.write("src/game.rs", "app.add_systems(FixedUpdate, move_player);\nlet jump_buffer = PRIVATE;")
        for manifest in ('[dependencies]\nbevy = "0.15"', '[workspace.dependencies.bevy]\nversion = "0.15"',
                         '[dependencies]\ngame = { package = "bevy", path = "PRIVATE" }',
                         '[target.\'cfg(windows)\'.dependencies]\ngame = { package = "bevy", version = "0.15" }',
                         '[dependencies]\nbevy.workspace = true'):
            self.write("Cargo.toml", manifest)
            scan = project.inspect_project(self.root)
            self.assertEqual(("bevy", None), (scan["engine"], scan["version"]))
            self.assertEqual(["bevy", "MovePlayer", "jump-buffering"], [e["detail"] for e in scan["evidence"]])
            self.assertNotIn("PRIVATE", json.dumps(scan))
        self.write("package.json", '{"dependencies":{"three":"*"}}')
        self.assertEqual("unknown", project.inspect_project(self.root)["engine"])

    def test_threejs_npm_alias_target(self):
        for spec, expected in (("npm:another-package@1", "unknown"), ("npm:three-extra@1", "unknown"),
                               ("npm:three@^0.180.0", "threejs")):
            with self.subTest(spec=spec):
                self.write("package.json", json.dumps({"dependencies": {"three": spec}}))
                self.assertEqual(expected, project.inspect_project(self.root)["engine"])

    def test_fixed_update_alone_is_not_a_controller(self):
        self.write("Assets/Music.cs", "AudioSource music;\nvoid FixedUpdate() { music.Play(); }")
        scan = project.inspect_project(self.root)
        self.assertEqual(["audio"], [item["kind"] for item in scan["evidence"]])

    def test_unrelated_manifests_malformed_content_and_no_guess_from_source(self):
        self.write("nested/package.json", '{"dependencies":{"three":"*"}}')
        self.write("app.mjs", "new THREE.WebGLRenderer()")
        self.write("player.c", "PlayerMovement")
        self.write("Cargo.toml", '[package]\nname="bevy"\n[dependencies]\nbevy={package="other",version="1"}')
        for value in ('{"scripts":{"three":"PRIVATE"}}', '{"dependencies":{"three":1}}',
                      '["three"]', '{"three":"PRIVATE"', '[' * 5000):
            self.write("package.json", value)
            scan = project.inspect_project(self.root)
            self.assertEqual("unknown", scan["engine"])
            self.assertEqual(["WebGLRenderer", "PlayerMovement"], [e["detail"] for e in scan["evidence"]])
            self.assertNotIn("PRIVATE", json.dumps(scan))
        self.write("Cargo.toml", '[dependencies]\nbevy="PRIVATE')
        self.assertNotIn("PRIVATE", json.dumps(project.inspect_project(self.root)))
        with patch.object(project, "tomllib", None):
            self.assertIn("3.11", " ".join(project.inspect_project(self.root)["warnings"]))

    def test_unity(self):
        self.write("ProjectSettings/ProjectVersion.txt", "\ufeffm_EditorVersion: 6000.0.31f1\n")
        self.write("Assets/Hero.cs", """// Rigidbody is an old approach
CharacterController motor;
Animator animator;
animator.applyRootMotion = false;
float jumpBufferTime, coyoteTimer;
if (motor.isGrounded) Check();
""")
        result = project.inspect_project(self.root)
        self.assertEqual(("unity", "6000.0.31f1"), (result["engine"], result["version"]))
        hits = {item["detail"]: item for item in result["evidence"]}
        self.assertNotIn("Rigidbody", hits)
        self.assertEqual("controller", hits["CharacterController"]["kind"])
        self.assertEqual("Assets/Hero.cs", hits["CharacterController"]["path"])
        self.assertEqual(2, hits["CharacterController"]["line"])
        self.assertEqual("animation", hits["Animator"]["kind"])
        self.assertEqual("root-motion", hits["applyRootMotion"]["kind"])
        self.assertEqual("jump-buffering", hits["jump-buffering"]["term_id"])
        self.assertEqual(5, hits["coyote-time"]["line"])
        self.assertEqual(6, hits["ground-detection"]["line"])
        self.assertIn("braking twice", " ".join(result["guidance"]))
        self.assertEqual(result, project.inspect_project(str(self.root)))

    def test_godot_feature_version_and_scene(self):
        self.write("project.godot", 'config_version=5\nconfig/features=PackedStringArray("4.4", "Mobile")')
        self.write("hero.tscn", '[node type="CharacterBody3D"]\n[node type="AnimationTree"]')
        self.write("hero.gd", "var wall_jump_timer = 0\nvar delta_pos = tree.get_root_motion_position()")
        report = project.inspect_project(self.root)
        self.assertEqual(("godot", "4.4"), (report["engine"], report["version"]))
        self.assertIn("feature version", " ".join(report["warnings"]))
        hits = {item["detail"]: item["line"] for item in report["evidence"]}
        self.assertEqual(2, hits["4.4"])
        self.assertEqual(1, hits["CharacterBody3D"])
        self.assertEqual(2, hits["AnimationTree"])
        self.assertEqual(1, hits["wall-jump"])
        self.assertEqual(2, hits["get_root_motion_position"])

    def test_unreal(self):
        self.write("Demo.uproject", '{\n "EngineAssociation": "5.5"\n}')
        self.write("Source/Demo/Private/Hero.cpp", """UCharacterMovementComponent* Move;
UAnimInstance* Instance;
Instance->RootMotionMode = ERootMotionMode::IgnoreRootMotion;
Move->BrakingDecelerationWalking = 100;
""")
        report = project.inspect_project(self.root)
        self.assertEqual(("unreal", "5.5"), (report["engine"], report["version"]))
        self.assertEqual({"controller", "root-motion", "animation", "mechanic", "engine", "version"},
                         {item["kind"] for item in report["evidence"]})
        self.assertIn("deceleration", [item.get("term_id") for item in report["evidence"]])

    def test_do_not_guess_from_code_or_ambiguous_markers(self):
        self.write("other/project.godot", "config_version=5")
        self.write("hero.cs", "CharacterController character;")
        self.assertEqual("unknown", project.inspect_project(self.root)["engine"])
        self.write("Demo.uproject", '{"EngineAssociation":"PRIVATE-VALUE"}')
        report = project.inspect_project(self.root)
        self.assertEqual("unreal", report["engine"])
        self.assertIsNone(report["version"])
        self.assertNotIn("PRIVATE-VALUE", json.dumps(report))
        self.write("project.godot", 'config/features=PackedStringArray("4.2")')
        report = project.inspect_project(self.root)
        self.assertEqual("unknown", report["engine"])
        self.assertIsNone(report["version"])
        self.assertIn("Multiple project markers", " ".join(report["warnings"]))

    def test_skip_sensitive_generated_and_translator_files(self):
        for relative in (
            "Library/F.cs", ".godot/f.gd", "tools/game-dev-translator/Hero.cs",
            "Temp/hero.cs", ".env", "Assets/Secrets.cs", "PrivateKey.cs",
            "credentials/Hero.cs", "Intermediate/x.cpp", "config.json", "Game.uasset",
            ".git/ignored.gd", "secret-token.cs", "Player.generated.h", "Hero.g.cs",
        ):
            self.write(relative, "Rigidbody source_canary;")
        self.write("Game.cs", "CharacterController source_canary;")
        result = project.inspect_project(self.root)
        self.assertEqual(1, result["files_scanned"])
        self.assertEqual(["Game.cs"], [item["path"] for item in result["evidence"]])
        self.assertNotIn("source_canary", json.dumps(result))
        self.assertNotIn(str(self.root), json.dumps(result))

    def test_skips_linked_entries_and_rejects_linked_root(self):
        other = self.root.parent / "Other"
        other.mkdir()
        (other / "hero.gd").write_text("CharacterBody2D", encoding="utf-8")
        (other / "sub").mkdir()
        link = self.root / "linked"
        try:
            link.symlink_to(other, target_is_directory=True)
            (self.root / "player.gd").symlink_to(other / "hero.gd")
        except OSError as error:
            self.skipTest(f"Cannot create symlinks on this host ({error})")
        report = project.inspect_project(self.root)
        self.assertEqual([], report["evidence"])
        self.assertIn("symlinks", " ".join(report["warnings"]))
        for linked_root in (link, link / "sub"):
            with self.assertRaises(ValueError):
                project.inspect_project(linked_root)

    def test_hard_linked_scripts_and_markers_skipped_at_both_checks(self):
        external = self.root.parent / "other.txt"
        external.write_text('config/features=PackedStringArray("4.4")\nCharacterBody2D', encoding="utf-8")
        names = ["project.godot", "hero.gd", "package.json", "Cargo.toml", "game.rs", "game.ts"]
        try:
            for name in names:
                (self.root / name).hardlink_to(external)
        except OSError as error:
            self.skipTest(f"Cannot create hard links on this host ({error})")
        warnings = set()
        self.assertEqual([], list(project._candidates(self.root, warnings)))
        self.assertIn("hard links", " ".join(warnings))
        # Simulate links created after the paths were first discovered.
        with patch.object(project, "_candidates", return_value=names), patch.object(Path, "open") as opened:
            report = project.inspect_project(self.root)
            opened.assert_not_called()
        self.assertEqual("unknown", report["engine"])
        self.assertIsNone(report["version"])
        self.assertEqual([], report["evidence"])

    def test_rechecks_ancestors_between_discovery_and_read(self):
        relative = "Source/Units/hero.gd"
        self.write(relative, "CharacterBody2D")
        discovered = list(project._candidates(self.root, set()))
        self.assertEqual([relative], discovered)
        folder = self.root / "Source"
        outside = self.root.parent / "Other"
        folder.rename(outside)
        try:
            folder.symlink_to(outside, target_is_directory=True)
        except OSError as error:
            self.skipTest(f"Cannot create symlinks on this host ({error})")
        with patch.object(project, "_candidates", return_value=discovered), patch.object(Path, "open") as opened:
            report = project.inspect_project(self.root)
            opened.assert_not_called()
        self.assertEqual([], report["evidence"])
        self.assertIn("linked directories", " ".join(report["warnings"]))

    def test_reparse_attribute(self):
        info = SimpleNamespace(st_mode=stat.S_IFDIR, st_file_attributes=stat.FILE_ATTRIBUTE_REPARSE_POINT)
        self.assertTrue(project._linked(info))

    def test_limits_and_invalid_text(self):
        self.write("a.cs", "Rigidbody" * 100)
        self.write("b.cs", "Rigidbody\0")
        (self.root / "c.cs").write_bytes(b"Rigidbody\xff")
        self.write("deep/folder/hero.cs", "Rigidbody")
        self.write("project.godot", "config_version=5")
        with patch.multiple(project, MAX_FILE_BYTES=50, MAX_DEPTH=1):
            report = project.inspect_project(self.root)
        warnings = " ".join(report["warnings"])
        for phrase in ("binary", "non-UTF-8", "too large", "depth limit"):
            self.assertIn(phrase, warnings)
        self.assertEqual(["engine"], [item["kind"] for item in report["evidence"]])
        with patch.object(project, "MAX_FILES", 1):
            report = project.inspect_project(self.root)
        self.assertEqual(1, report["files_scanned"])
        self.assertEqual("godot", report["engine"])
        self.assertIn("limit reached", " ".join(report["warnings"]))
        with patch.object(project, "MAX_ENTRIES", 1):
            self.assertIn("Entry limit", " ".join(project.inspect_project(self.root)["warnings"]))

    def test_unity_marker_before_large_assets_folder(self):
        self.write("ProjectSettings/ProjectVersion.txt", "m_EditorVersion: 2022.3.1f1")
        for i in range(8):
            self.write(f"Assets/{i}.cs", "CharacterController cc;\nAnimator anim;")
        with patch.object(project, "MAX_ENTRIES", 4):
            report = project.inspect_project(self.root)
        self.assertEqual("2022.3.1f1", report["version"])
        self.assertIn("Entry limit", " ".join(report["warnings"]))
        with patch.object(project, "MAX_EVIDENCE", 3):
            report = project.inspect_project(self.root)
        self.assertEqual(3, len(report["evidence"]))
        self.assertIn("Evidence limit", " ".join(report["warnings"]))
        with patch.object(project, "MAX_BYTES", 30):
            report = project.inspect_project(self.root)
        self.assertEqual(1, report["files_scanned"])

    def test_cli(self):
        self.write("player.gd", "extends CharacterBody2D")
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(0, project.main([str(self.root), "--json"]))
        self.assertEqual(project.inspect_project(self.root), json.loads(out.getvalue()))
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(0, project.main([str(self.root)]))
        self.assertIn("player.gd:1", out.getvalue())
        for path in (self.root / "missing", self.root / "player.gd"):
            with contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(1, project.main([str(path)]))


if __name__ == "__main__":
    unittest.main()
