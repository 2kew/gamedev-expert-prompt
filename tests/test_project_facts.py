"""Exercise settings extraction without an engine, a repository crawl or project code."""

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import project
import project_facts


class FactTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve() / "Game"
        self.root.mkdir()

    def write(self, relative, text):
        path = self.root / relative
        path.parent.mkdir(exist_ok=True, parents=True)
        path.write_text(text, encoding="utf-8")
        return path

    def inspect(self):
        scan = project.inspect_project(self.root)
        original = json.dumps(scan)
        result = project_facts.inspect(self.root, scan)
        self.assertEqual(original, json.dumps(scan))
        encoded = json.dumps(result, allow_nan=False)
        self.assertNotIn("CANARY", encoded)
        self.assertNotIn(self.root.as_posix(), encoded)
        for fact in result["facts"]:
            self.assertGreaterEqual(fact["line"], 1)
            self.assertIn(fact["kind"], ("configured", "signal", "inferred"))
            self.assertFalse(Path(fact["path"]).is_absolute())
        self.warnings = " ".join(result["warnings"])
        self.facts = result["facts"]
        return {item["key"]: item["value"] for item in self.facts}

    def test_godot_configuration_and_distinct_scene_owners(self):
        self.write("project.godot", """\ufeffconfig_version=5
[application]
config/features=PackedStringArray("4.4", "Forward Plus")
run/main_scene="res://Levels/Start Here.tscn"
config/name="CANARY"
[rendering]
renderer/rendering_method="forward_plus"
renderer/rendering_method.mobile="mobile" ; applies on mobile
[physics]
common/physics_ticks_per_second=120
common/physics_interpolation=false
3d/default_gravity=18.5
[display]
window/size/viewport_width=1280
window/size/viewport_height=720
""")
        self.write("export_presets.cfg", """[preset.0]
platform="Windows Desktop"
[preset.0.options]
platform="Web"
password="CANARY"
[preset.1]
platform="Android"
[preset.2]
platform="CANARY"
""")
        self.write("Levels/Start Here.tscn", """[gd_scene load_steps=2 format=3]
[sub_resource type="Environment" id="Environment_CANARY"]
fog_enabled = true
volumetric_fog_enabled = false
[node name="Hero" type="CharacterBody3D"]
[node name="View" type="Camera3D" parent="."]
fov = 75.5
current = true
projection = 0
[node name="Other" type="Camera3D" parent="."]
current = false
[node name="Sun" type="DirectionalLight3D" parent="."]
light_energy = 2.5
shadow_enabled = true
[node name="CANARY" type="Node"]
current = true
fov = 42
""")
        self.write("Unused.tscn", '[node type="Camera2D"]')
        found = self.inspect()
        self.assertFalse(self.warnings)
        self.assertEqual("Levels/Start Here.tscn", found["startup_scene"])
        self.assertEqual("Forward+", found["render_pipeline"])
        self.assertEqual("Mobile", found["mobile_render_pipeline"])
        self.assertEqual(120, found["physics_ticks_per_second"])
        self.assertIs(False, found["physics_interpolation"])
        self.assertEqual(18.5, found["gravity_3d"])
        self.assertEqual(1280, found["viewport_width"])
        self.assertEqual(720, found["viewport_height"])
        self.assertEqual(["Windows Desktop", "Android"], [f["value"] for f in self.facts if f["key"] == "export_platform"])
        self.assertEqual("CharacterBody3D", found["component"])
        self.assertEqual("Camera3D", found["camera"])
        self.assertEqual("Perspective", found["camera_projection"])
        self.assertEqual(75.5, found["camera_fov_degrees"])
        self.assertEqual([(6, 8, True), (10, 11, False)], [
            (f["owner_line"], f["line"], f["value"]) for f in self.facts if f["key"] == "camera_current"
        ])
        self.assertIs(True, found["fog_enabled"])
        self.assertIs(False, found["volumetric_fog_enabled"])
        self.assertIs(True, found["light_shadows"])
        self.assertEqual("DirectionalLight3D", found["light"])
        self.assertEqual(2.5, found["light_energy"])
        self.assertTrue(all(f["kind"] == "configured" for f in self.facts))

    def test_godot_description_cannot_select_a_scene_or_change_section(self):
        self.write("Fake.tscn", '[node type="Camera3D"]\nfov = 40')
        for separator in ("\n", "\u2028", "\u0085"):
            with self.subTest(separator=repr(separator)):
                description = separator.join([
                    r'config/description="CANARY ; escaped quote \"',
                    "[physics]", "common/physics_ticks_per_second=30",
                    "[application]", "run/main_scene=res://Fake.tscn", r'end\\" ; "',
                ])
                self.write("project.godot", f'[application]\n{description}\nrun/max_fps=90 ; "')
                with patch.object(project_facts._Report, "read", autospec=True,
                                  side_effect=project_facts._Report.read) as read:
                    self.assertEqual({"max_fps": 90}, self.inspect())
                    self.assertNotIn("Fake.tscn", [call.args[1] for call in read.call_args_list])
                self.assertEqual(8 if separator == "\n" else 3, self.facts[0]["line"])

    def test_godot_scene_and_presets_ignore_multiline_strings(self):
        self.write("project.godot", '[application]\nrun/main_scene="res://Main.tscn" ; "')
        self.write("export_presets.cfg", '[preset.0]\nname="CANARY\nplatform=Web\nend"\nplatform="Android"')
        self.write("Main.tscn", '[node name="A;B" type="Camera3D"] ; "\n'
                   'editor_description = "' + "x" * project_facts.MAX_LINE + '\n'
                   'CANARY ; \\"quoted\\"\u2028fov = 33\u0085\n'
                   'fov = 40\n[node type=\\"Camera2D\\"]\nenabled = true\nend" ; "\n'
                   'current = false ; "\nfov = 80\n'
                   'editor_description = "unterminated\nfov = 12')
        self.assertEqual({"startup_scene": "Main.tscn", "camera": "Camera3D", "export_platform": "Android",
                          "camera_current": False, "camera_fov_degrees": 80}, self.inspect())
        self.assertEqual([(1, 8), (1, 9)], [(f["owner_line"], f["line"]) for f in self.facts if "owner_line" in f])
        self.assertEqual(5, len(self.facts))

    def test_godot_unicode_separators_do_not_end_comments(self):
        self.write("project.godot", '[application]\nrun/main_scene="res://Main.tscn"\n'
                   '; "\u2028run/main_scene="res://Fake.tscn"\u0085[physics]\nrun/max_fps=60')
        self.write("Main.tscn", '; "\u0085[node type="Camera2D"]\n[node type="Camera3D"]\n'
                   'current = true ; "\u2028fov = 42')
        self.assertEqual({"startup_scene": "Main.tscn", "camera": "Camera3D",
                          "camera_current": True, "max_fps": 60}, self.inspect())
        self.assertEqual([4, 2, 2, 3], [fact["line"] for fact in self.facts])

    def test_godot_multiline_header_ends_previous_camera(self):
        self.write("project.godot", '[application]\nrun/main_scene="res://Main.tscn"')
        self.write("Main.tscn", '[node type="Camera3D"]\n[node type="Node" groups=["one\ntwo"]]\nfov = 35')
        self.assertEqual({"startup_scene": "Main.tscn", "camera": "Camera3D"}, self.inspect())

    def test_godot_quoted_scalars_are_strings(self):
        self.write("project.godot", """[application]
run/main_scene="res://Main.tscn"
run/max_fps="60"
[physics]
common/physics_ticks_per_second="120"
common/physics_interpolation="false"
3d/default_gravity="9.8" ; quoted
""")
        self.write("Main.tscn", '[node type="Camera3D"]\nfov = "65"\ncurrent = "true"\nprojection = "1"')
        self.assertEqual({"startup_scene": "Main.tscn", "camera": "Camera3D"}, self.inspect())

    def test_uid_only_checks_scene_candidates_in_scan(self):
        self.write("project.godot", '[application]\nrun/main_scene="uid://abcd123"')
        candidate = '[gd_scene format=3 uid="uid://abcd123"]\n[node type="Camera2D"]\nenabled = false'
        self.write("A.tscn", candidate)
        self.write("B.tscn", '[gd_scene format=3 uid="uid://other"] ; uid="uid://abcd123"]\n[node type="Camera2D"]')
        scan = project.inspect_project(self.root)
        with patch("os.scandir", side_effect=AssertionError("second crawl")):
            result = project_facts.inspect(self.root, scan)
        self.assertEqual(dict(key="startup_scene", value="A.tscn", path="project.godot",
                              line=2, kind="inferred"), result["facts"][0])
        self.assertIs(False, self.inspect()["camera_enabled"])
        self.write("B.tscn", candidate)
        self.assertEqual({}, self.inspect())
        self.assertIn("UID", self.warnings)

    def test_unity_indented_text_is_not_a_scene_list(self):
        self.write("ProjectSettings/ProjectVersion.txt", "m_EditorVersion: 6000.0.31f1")
        self.write("ProjectSettings/EditorBuildSettings.asset",
                   "EditorBuildSettings:\n  description: |\n    m_Scenes:\n    - enabled: 1\n      path: Assets/Fake.unity")
        self.assertNotIn("startup_scene", self.inspect())

    def test_unity_build_scene_and_settings(self):
        self.write("ProjectSettings/ProjectVersion.txt", "m_EditorVersion: 6000.0.31f1")
        self.write("ProjectSettings/EditorBuildSettings.asset", """%YAML 1.1
--- !u!1045 &1
EditorBuildSettings:
  m_Scenes:
  - enabled: 0
    path: Assets/Other.unity
  - enabled: 1
    path: Assets/Scenes/Intro.unity
    guid: CANARY
  - enabled: 1
    path: Assets/Other.unity
""")
        self.write("ProjectSettings/TimeManager.asset", "TimeManager:\n  Fixed Timestep: 0.02\n  m_TimeScale: 1\n")
        self.write("ProjectSettings/ProjectSettings.asset", "PlayerSettings:\n  activeInputHandler: 1\n  password: CANARY")
        self.write("ProjectSettings/GraphicsSettings.asset",
                   "GraphicsSettings:\n  m_CustomRenderPipeline: {fileID: 11400000, guid: " + "a" * 32 + ", type: 2}")
        self.write("Assets/Other.unity", "Rigidbody2D:\n")
        self.write("Assets/Scenes/Intro.unity", """%YAML 1.1
--- !u!104 &1
RenderSettings:
  m_Fog: 1
--- !u!20 &42
Camera:
  m_Enabled: 0
  field of view: 65
  orthographic: 1
  orthographic size: 5
--- !u!108 &55
Light:
  m_Type: 1
  m_Intensity: 3
  m_Shadows:
    m_Type: 2
--- !u!143 &90
CharacterController:
--- !u!95 &91
Animator:
  m_ApplyRootMotion: 0
--- !u!114 &92
MonoBehaviour:
  m_ApplyRootMotion: 1
""")
        found = self.inspect()
        self.assertFalse(self.warnings)
        self.assertEqual("Scriptable", found["render_pipeline"])
        self.assertEqual("Input System", found["input_handler"])
        self.assertEqual(0.02, found["fixed_timestep_seconds"])
        self.assertEqual("Assets/Scenes/Intro.unity", found["startup_scene"])
        self.assertEqual("Orthographic", found["camera_projection"])
        self.assertIs(False, found["camera_enabled"])
        self.assertEqual(65, found["camera_fov_degrees"])
        self.assertIs(True, found["fog_enabled"])
        self.assertEqual("Directional", found["light_type"])
        self.assertEqual(3, found["light_intensity"])
        self.assertIs(False, found["apply_root_motion"])
        self.assertEqual(["CharacterController", "Animator"], [f["value"] for f in self.facts if f["key"] == "component"])
        self.write("ProjectSettings/GraphicsSettings.asset", "GraphicsSettings:\n  m_CustomRenderPipeline: {fileID: 0}")
        self.write("ProjectSettings/EditorBuildSettings.asset",
                   "  m_Scenes:\n  - enabled: 1\n    path: Assets/../CANARY.unity\n  - enabled: 1\n    path: Assets/Other.unity")
        found = self.inspect()
        self.assertEqual("Built-in", found["render_pipeline"])
        self.assertNotIn("startup_scene", found)
        self.assertIn("unsafe", self.warnings)

    def test_unreal_sections_and_map_roles(self):
        self.write("Demo.uproject", '{"EngineAssociation": "5.5"}')
        self.write("Config/DefaultEngine.ini", """[/Script/EngineSettings.GameMapsSettings]
EditorStartupMap=/Game/Maps/Workshop.Workshop
GameDefaultMap=/Game/Maps/Lobby.Lobby
[/Script/HardwareTargeting.HardwareTargetingSettings]
TargetedHardwareClass=Mobile
[/Script/Engine.RendererSettings]
r.DynamicGlobalIlluminationMethod=1
r.DefaultFeature.Bloom=False
r.ReflectionMethod=2
r.Shadow.Virtual.Enable=1
[/Script/Engine.PhysicsSettings]
bSubstepping=True
MaxSubstepDeltaTime=0.016667
DefaultGravityZ=-980.000000
[/Script/Engine.Engine]
bUseFixedFrameRate=False
FixedFrameRate=60.000000
[Other]
r.DynamicGlobalIlluminationMethod=0
TargetedHardwareClass=Desktop
GameDefaultMap=/Game/CANARY
""")
        self.assertEqual({
            "editor_startup_map": "/Game/Maps/Workshop.Workshop", "startup_scene": "/Game/Maps/Lobby.Lobby",
            "target_hardware": "Mobile", "global_illumination": "Lumen", "bloom_enabled": False,
            "reflections": "Screen Space", "virtual_shadow_maps": True, "physics_substepping": True,
            "max_substep_seconds": 0.016667, "gravity_z": -980, "fixed_frame_rate_enabled": False,
            "fixed_frame_rate": 60,
        }, self.inspect())

    def test_unreal_quotes_only_apply_to_text_settings(self):
        self.write("Demo.uproject", "{}")
        self.write("Config/DefaultEngine.ini", """[/Script/EngineSettings.GameMapsSettings]
GameDefaultMap="/Game/Maps/Lobby.Lobby"
[/Script/HardwareTargeting.HardwareTargetingSettings]
TargetedHardwareClass="Desktop"
[/Script/Engine.PhysicsSettings]
bSubstepping="True"
MaxSubsteps="4"
""")
        self.assertEqual({"startup_scene": "/Game/Maps/Lobby.Lobby", "target_hardware": "Desktop"}, self.inspect())

    def test_threejs_and_bevy_signals(self):
        manifest = self.write("package.json", '{"dependencies":{"three":"*"}}')
        self.write("src/main.ts", "// OrthographicCamera\nnew THREE.PerspectiveCamera(CANARY)\nrequestAnimationFrame(tick)")
        self.write("src/game.ts", "new THREE.WebGLRenderer()")
        self.assertEqual({"camera": "PerspectiveCamera", "render_pipeline": "WebGLRenderer",
                          "update_loop": "requestAnimationFrame"}, self.inspect())
        self.assertTrue(all(f["kind"] == "signal" for f in self.facts))
        manifest.unlink()
        self.write("Cargo.toml", '[dependencies]\nbevy = "0.15"')
        self.write("src/main.rs", "app.add_systems(FixedUpdate, CANARY);\ncommands.spawn(Camera3d::default());")
        expected = {"camera": "Camera3d", "update_loop": "FixedUpdate"} if project.tomllib else {}
        self.assertEqual(expected, self.inspect())

    def test_update_hooks_are_signals_from_scanned_gameplay_files(self):
        self.write("project.godot", "[physics]\ncommon/physics_ticks_per_second=90")
        self.write("player.gd", "extends CharacterBody3D\nfunc _physics_process(delta): # _process\n    pass")
        self.write("unrelated.gd", "func _process(delta):\n    pass")
        self.assertEqual({"physics_ticks_per_second": 90, "update_loop": "_physics_process"}, self.inspect())
        self.assertEqual({"key": "update_loop", "value": "_physics_process", "path": "player.gd",
                          "line": 2, "kind": "signal"}, self.facts[-1])

    def test_ambiguous_and_invalid_roots(self):
        self.write("Demo.uproject", "{}")
        self.write("project.godot", "[physics]\ncommon/physics_ticks_per_second=120")
        self.assertEqual({}, self.inspect())
        self.assertIn("marker", self.warnings)
        with self.assertRaises(ValueError):
            project_facts.inspect(self.root / "missing", {"engine": "unknown"})

    def test_unsafe_references_malformed_values_and_sensitive_files(self):
        for value in ("../CANARY", "C:/CANARY", "/CANARY", r"..\CANARY", "secrets/CANARY",
                      "Temp/CANARY", ".hidden/CANARY", "aux", "foo:CANARY", "a/./CANARY"):
            with self.subTest(value=value):
                self.write("project.godot", f'[application]\nrun/main_scene="res://{value}.tscn"\n'
                           "[physics]\ncommon/physics_ticks_per_second=NaN\n3d/default_gravity=1e9999\n"
                           "[rendering]\nrenderer/rendering_method=CANARY")
                self.assertEqual({}, self.inspect())
                self.assertIn("unsafe", self.warnings)

    def test_limits_changed_files_binary_and_encoding(self):
        self.write("project.godot", '[application]\nrun/main_scene="res://a.tscn"\nrun/max_fps=90')
        scene = self.write("a.tscn", '[node type="Camera3D"]\n' * 100)
        with patch.object(project_facts, "MAX_FILE_BYTES", 100):
            self.assertNotIn("camera", self.inspect())
            self.assertIn("too large", self.warnings)
        with patch.object(project_facts, "MAX_FACTS", 3):
            self.inspect()
            self.assertEqual(3, len(self.facts))
            self.assertIn("fact limit", self.warnings)
        with patch.object(project_facts, "MAX_FILES", 1):
            self.assertNotIn("camera", self.inspect())
            self.assertIn("read limit", self.warnings)
        for data in (b"\0", b"\xff"):
            scene.write_bytes(b'[node type="Camera3D"]\n' + data)
            self.assertNotIn("camera", self.inspect())
            self.assertTrue(self.warnings)
        scene.unlink()
        self.assertEqual("a.tscn", self.inspect()["startup_scene"])
        self.assertIn("missing", self.warnings)

    def test_hard_links_and_changed_ancestors(self):
        self.write("project.godot", '[application]\nrun/main_scene="res://Levels/a.tscn"')
        scene = self.write("Levels/a.tscn", '[node type="Camera3D"]')
        scan = project.inspect_project(self.root)
        outside = self.root.parent / "external"
        try:
            outside.hardlink_to(scene)
        except OSError as error:
            self.skipTest(str(error))
        report = project_facts.inspect(self.root, scan)
        self.assertEqual(["startup_scene"], [f["key"] for f in report["facts"]])
        self.assertIn("linked", " ".join(report["warnings"]))
        outside.unlink()
        folder = scene.parent
        folder.rename(outside)
        try:
            folder.symlink_to(outside, target_is_directory=True)
        except OSError as error:
            self.skipTest(str(error))
        report = project_facts.inspect(self.root, scan)
        self.assertEqual(["startup_scene"], [f["key"] for f in report["facts"]])
        self.assertIn("linked", " ".join(report["warnings"]))


if __name__ == "__main__":
    unittest.main()
