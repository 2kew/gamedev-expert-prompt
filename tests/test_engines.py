"""Check offline engine advice against catalog entries and small project fixtures."""

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from urllib.parse import urlsplit

import engines
import gamedev
import project
import vocabulary


class AdviceTests(unittest.TestCase):
    def test_every_glossary_entry_and_mechanic_has_a_route(self):
        rows = vocabulary.load()
        self.assertGreaterEqual(len(rows), 1198)
        terms, _ = gamedev.load(gamedev.DATA_DIR)
        hosts = {"godot": "docs.godotengine.org", "unity": "docs.unity3d.com", "unreal": "dev.epicgames.com",
                 "threejs": "threejs.org", "bevy": "docs.rs", "custom": "gameprogrammingpatterns.com"}
        keys = {"engine", "domain", "components", "approach", "pitfall", "performance", "check", "url"}
        for engine, host in hosts.items():
            for concept in [r["term"] for r in rows] + [t["id"] for t in terms]:
                with self.subTest(engine=engine, concept=concept):
                    row, = engines.advise(engine, [concept])
                    self.assertEqual(keys, set(row))
                    self.assertEqual(engine, row["engine"])
                    self.assertTrue(all(isinstance(row[k], str) and row[k] for k in keys - {"components"}))
                    self.assertIsInstance(row["components"], list)
                    self.assertTrue(row["components"])
                    self.assertTrue(all(isinstance(c, str) and c for c in row["components"]))
                    url = urlsplit(row["url"])
                    self.assertEqual(("https", host), (url.scheme, url.hostname))

    def test_specialist_routes(self):
        for engine in gamedev.ENGINES:
            result = engines.advise(engine, ["Perspective projection", "Ping-pong delay", "Live region"])
            self.assertEqual([r["domain"] for r in result], ["camera", "audio", "ui"])

    def test_routes_are_distinct_and_ordered(self):
        concepts = ["Volumetric fog", "Low-pass filter", "Behavior tree", "Blend tree", "camera-damping",
                    "Network dormancy", "Particle burst", "Roughness map", "jump-buffering", "hitbox"]
        expected = ["graphics", "audio", "ai", "animation", "camera", "networking", "vfx", "materials",
                    "movement", "combat"]
        results = [engines.advise(engine, concepts) for engine in gamedev.ENGINES]
        for rows in results:
            self.assertEqual(expected, [r["domain"] for r in rows])
        for group in zip(*results):
            for key in ("approach", "pitfall", "performance", "check", "url"):
                self.assertEqual(len(results), len({row[key] for row in group}))

    def test_library_and_custom_routes(self):
        for engine, movement, shot, post in (
            ("bevy", "FixedUpdate", "MeshRayCast", "Camera3d"),
            ("threejs", "Object3D", "Raycaster", "EffectComposer"),
            ("custom", "fixed simulation step", "ray query", "fullscreen pass"),
        ):
            scan = {"engine": "unknown", "evidence": [{"kind": "controller", "detail": "PRIVATE"}]}
            rows = engines.advise(engine, ["wall-jump", "Hitscan", "Bloom"], scan)
            for row, component in zip(rows, [movement, shot, post], strict=True):
                self.assertIn(component, row["components"])
                self.assertNotIn("editor version", row["pitfall"])
                self.assertNotIn("PRIVATE", json.dumps(row))
        self.assertEqual([], engines.advise(None, ["wall-jump"], scan))
        with self.assertRaises(ValueError):
            engines.advise("custom", ["wall-jump"], {"engine": "bevy"})

    def test_precise_terms_variants_and_rule_fallback(self):
        for engine in gamedev.ENGINES:
            rows = engines.advise(engine, ["Weapon bloom", "Bloom", "Music stems", "hitstop", "camera-shake"])
            self.assertEqual(["combat", "graphics", "audio", "combat", "camera"], [r["domain"] for r in rows])
            row, = engines.advise(engine, ["Mulligan"])
            self.assertEqual("systems", row["domain"])
            self.assertIn(next(r["check"] for r in vocabulary.load() if r["term"] == "Mulligan"), row["check"])

    def test_empty_unknown_conflicting_and_repeat_calls(self):
        self.assertEqual([], engines.advise(None, ["height fog"]))
        self.assertEqual([], engines.advise("unknown", ["camera-shake"]))
        self.assertEqual([], engines.advise("unity", ["not a resolved term"]))
        self.assertEqual([], engines.advise("godot", []))
        with self.assertRaises(ValueError):
            engines.advise("unity", ["hitstop"], {"engine": "godot"})
        row, = engines.advise("Unity", ["hitstop", "Hit stop"])
        row["components"].clear()
        self.assertTrue(engines.advise("unity", ["hitstop"])[0]["components"])

    def test_foot_and_dialogue_routes_match_the_engine(self):
        for engine, ik, duck in (
            ("unity", "OnAnimatorIK", "AudioMixerSnapshot.TransitionTo"),
            ("godot", "SkeletonModifier3D", "AudioEffectCompressor"),
            ("unreal", "Two Bone IK", "Sound Mix"),
        ):
            feet, music = engines.advise(engine, ["Foot IK", "Foot locking", "audio-ducking"])
            self.assertIn(ik, feet["components"])
            self.assertIn(duck, music["components"])

    def test_hitscan_uses_weapon_rays_instead_of_melee_overlap(self):
        for engine, component in (("unity", "Physics.Raycast"), ("godot", "RayCast3D"),
                                  ("unreal", "Line Trace By Channel")):
            shot, melee = engines.advise(engine, ["Hitscan", "hitbox"])
            self.assertIn(component, shot["components"])
            self.assertNotIn(component, melee["components"])

    def test_no_untrusted_labels_or_paths_in_advice(self):
        scan = {"engine": "godot", "version": "PRIVATE_VALUE", "evidence": [
            {"kind": "controller", "path": "PRIVATE_PATH", "detail": "CharacterBody2D"},
            {"kind": "controller", "detail": "PRIVATE_TEXT"},
        ]}
        rows = engines.advise(None, ["coyote time"], scan)
        self.assertIn("CharacterBody2D", rows[0]["components"])
        self.assertNotIn("PRIVATE", json.dumps(rows))


class ProjectLeadTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve() / "Game"
        self.root.mkdir()

    def write(self, rel, content):
        path = self.root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
        return path

    def test_shots_and_collection_do_not_get_melee_instructions(self):
        for engine in gamedev.ENGINES:
            spread, kick, pickup = engines.advise(engine, ["Weapon bloom", "Recoil", "auto-pickup"])
            self.assertIn("spread", spread["approach"])
            self.assertIn("fixed spread cone", engines.advise(engine, ["Bullet spread"])[0]["approach"])
            self.assertIn("recoil", kick["approach"])
            self.assertIn("inventory", pickup["approach"])
            self.assertNotIn("landing", pickup["check"])

    def test_isolated_2d_signals_and_godot_sections(self):
        self.write("project.godot", '[other]\nrenderer/rendering_method="forward_plus"\n'
                   '[rendering]\nrenderer/rendering_method="mobile"')
        self.write("Level.tscn", "CPUParticles2D\nNavigationRegion2D")
        scan = project.inspect_project(self.root)
        self.assertNotIn("Forward+", [e["detail"] for e in scan["evidence"]])
        fx, guard = engines.advise("godot", ["Particle burst", "Behavior tree"], scan)
        self.assertIn("CPUParticles2D", fx["components"])
        self.assertIn("NavigationAgent2D", guard["components"])
        clue = {"evidence": [{"kind": "combat", "detail": "OnTriggerEnter2D"}]}
        self.assertIn("Physics2D.OverlapCircle", engines.advise("unity", ["hitbox"], clue)[0]["components"])

    def test_dependency_scan_selects_library_guidance(self):
        self.write("package.json", '{"dependencies":{"three":"^0.180.0"}}')
        self.write("src/PRIVATE.ts", "new THREE.PerspectiveCamera()")
        scan = project.inspect_project(self.root)
        row, = engines.advise(None, ["camera-damping"], scan)
        self.assertEqual("threejs", row["engine"])
        self.assertIn("PerspectiveCamera", row["approach"])
        self.assertNotIn("PRIVATE", json.dumps(row))
        self.assertIn("revision", row["pitfall"])

    def test_unity_2d_and_pipeline(self):
        self.write("ProjectSettings/ProjectVersion.txt", "m_EditorVersion: 2022.3.1f1")
        self.write("Assets/Hero.cs", "Rigidbody2D body;\nOnTriggerEnter2D\nUniversalRenderPipelineAsset")
        self.write("Assets/FX.shader", "Shader PRIVATE_TEXT")
        self.write("Assets/Mix.mixer", "AudioMixerController")
        scan = project.inspect_project(self.root)
        self.assertNotIn("PRIVATE_TEXT", json.dumps(scan))
        self.assertEqual(4, scan["files_scanned"])
        movement, combat, fog, audio = engines.advise(None, ["wall-jump", "hitbox", "Light shafts", "Foley"], scan)
        self.assertIn("Rigidbody2D", movement["components"])
        self.assertIn("Physics2D.OverlapCircle", combat["components"])
        self.assertIn("2022.3.1f1", movement["pitfall"])
        self.assertIn("suggests URP", fog["pitfall"])
        self.assertIn("AudioMixerController", audio["approach"])
        self.write("Assets/Other.cs", "CharacterController")
        mixed, = engines.advise(None, ["wall-jump"], project.inspect_project(self.root))
        self.assertIn("CharacterController", mixed["components"])

    def test_godot_renderer_and_2d_pairs(self):
        self.write("project.godot", 'config/features=PackedStringArray("4.3")\n[rendering]\n'
                   'renderer/rendering_method="gl_compatibility"\nrenderer/rendering_method.mobile="PRIVATE_TEXT"')
        self.write("Level.tscn", "Camera2D\nNavigationAgent2D\nGPUParticles2D\nArea2D\nCharacterBody2D\nAudioStreamPlayer2D")
        self.write("Water.gdshader", "shader_type canvas_item;")
        scan = project.inspect_project(self.root)
        self.assertNotIn("PRIVATE_TEXT", json.dumps(scan))
        self.assertIn({"kind": "rendering", "detail": "Compatibility", "path": "project.godot", "line": 3},
                      scan["evidence"])
        rows = engines.advise(None, ["camera-collision", "Pathfinding", "Particle burst", "hitbox",
                                   "landing-recovery", "camera-shake", "Spatial audio", "Volumetric lighting"], scan)
        self.assertEqual(8, len(rows))
        for row in rows[:-1]:
            self.assertNotIn("3D", " ".join(row["components"]))
            self.assertNotIn("3d.html", row["url"])
        self.assertIn("Compatibility", rows[-1]["approach"])
        self.assertIn("feature version 4.3", rows[-1]["pitfall"])
        with patch.object(project, "MAX_EVIDENCE", 2):
            self.assertEqual(2, len(project.inspect_project(self.root)["evidence"]))

    def test_unreal_engine_signals(self):
        self.write("Game.uproject", '{"EngineAssociation":"5.5"}')
        identifiers = ["AAIController", "UCameraComponent", "UAnimMontage", "UAudioComponent",
                       "UNiagaraSystem", "UMaterialInstanceDynamic", "ApplyDamage", "DOREPLIFETIME",
                       "APostProcessVolume", "UCharacterMovementComponent"]
        self.write("Source/Private/Actor.cpp", "// ignored\n" + "\n".join(identifiers))
        self.write("Content/Actor.uasset", "UCameraShakeBase")
        scan = project.inspect_project(self.root)
        self.assertEqual(2, scan["files_scanned"])
        self.assertEqual(list(enumerate(identifiers, 2)), [(h["line"], h["detail"]) for h in scan["evidence"][2:]])
        row, = engines.advise(None, ["Server tick rate"], scan)
        self.assertIn("DOREPLIFETIME", row["approach"])

    def test_new_file_types_respect_privacy_limits_and_priority(self):
        for path in (".cache/X.shader", "Packages/X.hlsl", "Secrets.shadergraph", "ApiKey.anim",
                     "credentials/X.gdshader", "Saved/Voice.mixer", "Logs/X.mat"):
            self.write(path, "UNiagaraSystem")
        self.write("Assets/A.shader", "Shader")
        self.write("Assets/Z.cs", "NavMeshAgent")
        with patch.object(project, "MAX_FILES", 1):
            self.assertEqual("NavMeshAgent", project.inspect_project(self.root)["evidence"][0]["detail"])
        external = self.write("../Outside.mat", "UNiagaraSystem")
        try:
            (self.root / "Linked.mat").hardlink_to(external)
        except OSError as error:
            self.skipTest(f"Hard links unavailable ({error})")
        scan = project.inspect_project(self.root)
        self.assertEqual(2, scan["files_scanned"])
        self.assertNotIn("UNiagaraSystem", json.dumps(scan))


if __name__ == "__main__":
    unittest.main()
