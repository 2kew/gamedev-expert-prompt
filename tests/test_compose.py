import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

import build_guide
import compose
import gamedev


class CompositionTests(unittest.TestCase):
    def test_storing_a_jump_input_disambiguates_early_press(self):
        terms, games = gamedev.load(gamedev.DATA_DIR)
        catalog = terms, games, gamedev.load_graph(gamedev.DATA_DIR, terms)
        index = gamedev.LookupIndex(terms, games)
        for text in ("Store my jump input a moment before landing", "Queue a jump just before I land"):
            result = compose.compose(text, catalog=catalog, index=index)
            self.assertEqual(result["status"], "proposal")
            self.assertEqual(result["selected"], ["jump-buffering"])
        for text in ("jump just before landing", "don't queue a jump before landing",
                     "queue a jump or double jump before landing"):
            result = compose.compose(text, catalog=catalog, index=index)
            self.assertEqual(result["status"], "clarify")
            self.assertFalse(result["selected"])

    def test_authored_requests_retain_their_mechanic_or_offer_it_as_a_choice(self):
        terms, games = gamedev.load(gamedev.DATA_DIR)
        catalog = (terms, games, gamedev.load_graph(gamedev.DATA_DIR, terms))
        index = gamedev.LookupIndex(terms, games)
        for term in terms:
            for phrase in term["phrases"]:
                with self.subTest(phrase=phrase):
                    result = compose.compose(phrase, catalog=catalog, index=index)
                    self.assertIn(term["id"], result["selected"] + result["choices"])

    def test_short_hops_and_explicit_combinations(self):
        for query in ("a short hop should not stop me but a big jump should",
                      "short hops should keep momentum but big jumps should slow me down"):
            result = compose.compose(query)
            self.assertEqual([c["brake"] for c in result["cases"]], [0, 0, 4, 10])
            self.assertEqual(len({c["pose"] for c in result["cases"]}), 4)
            self.assertIn("5 m/s", result["landing_rules"][0])
        self.assertEqual(compose.compose("keep running at full speed on landing from a jump")["landing_mode"], "pose")
        for key in ("wall-jump", "dash"):
            result = compose.compose("landing recovery and " + key)
            self.assertIn(key, result["selected"])
        result = compose.compose("landing recovery", exclude=["wall-jump", "jump-buffering"])
        tests = str(result["components"][-1]["tests"]).lower()
        self.assertNotIn("wall", tests)
        self.assertNotIn("buffer", tests)
        self.assertEqual(compose.compose("jump buffering, do not use input buffering")["status"], "conflict")
        self.assertEqual(compose.compose("landing recovery or jump buffering")["status"], "clarify")
        self.assertEqual(compose.compose("slow on landing unless dashing or wall jumping")["status"], "clarify")
        for result in (compose.compose("dash and landing recovery"),
                       compose.compose("dash", include=["landing-recovery"])):
            self.assertEqual(set(result["selected"]), {"landing-recovery", "dash"})
        result = compose.compose("slow down when I land", exclude=["deceleration"])
        self.assertEqual(result["status"], "clarify")
        self.assertFalse(result["cases"])

    def test_slow_low_exception_beats_catalog_example(self):
        result = compose.compose("slow down when I land unless I was running fast or jumped high")
        self.assertEqual(result["status"], "proposal")
        self.assertEqual([c["brake"] for c in result["cases"]], [4, 0, 0, 0])
        self.assertEqual([c["exit"] for c in result["cases"]], [2.68, 7, 3, 7])
        self.assertIn("1.5 m", compose.markdown(result))
        self.assertTrue(any(e["target"] == "jump-buffering" and e["type"] == "exception"
                            for e in result["links"]))

    def test_conjunction_and_partial_exceptions(self):
        for phrase, expected in [
            ("unless fast and high", [4, 10, 4, 0]),
            ("except high jumps", [4, 10, 0, 0]),
            ("unless sprinting", [4, 0, 4, 0]),
            ("only after high jumps", [0, 0, 4, 10]),
            ("except wall jumps", [4, 10, 4, 10]),
        ]:
            with self.subTest(phrase):
                result = compose.compose("slow down on landing " + phrase)
                self.assertEqual([c["brake"] for c in result["cases"]], expected)
                self.assertEqual([c["blend_ms"] for c in result["cases"]], [40, 40, 70, 70])

    def test_pose_vs_only_wall(self):
        for phrase in ["don't slow me down when I land", "land heavily without losing speed",
                       "keep my speed on all landings including wall jumps"]:
            with self.subTest(phrase):
                result = compose.compose(phrase)
                self.assertEqual(result["landing_mode"], "pose")
                self.assertNotIn("deceleration", [c["id"] for c in result["components"]])
                self.assertTrue(all(not c["brake"] for c in result["cases"]))
        result = compose.compose("keep my speed when I land from a wall jump")
        self.assertEqual(result["landing_mode"], "wall-only")
        self.assertFalse(result["cases"])
        self.assertIn("ordinary jumps unchanged", compose.markdown(result))

    def test_uncertainty_without_invented_conditions(self):
        for query in ["slow down when I land a hit", "stop players attacking again right away",
                      "land a plane", "coyote time vs jump buffering", "Hades",
                      "do not slow on landing unless fast or high", "slow on landing unless poisoned"]:
            with self.subTest(query):
                result = compose.compose(query)
                self.assertEqual(result["status"], "clarify")
                self.assertFalse(result["cases"])
                self.assertTrue(result["questions"])
        self.assertEqual(compose.compose("slow down when I land a hit")["choices"], ["hitstop", "slow-motion"])

    def test_order_conflicts_and_exclusions(self):
        data = compose.compose("heavy hammer hits with no screen shake", include=["knockback"])
        self.assertEqual(data["selected"], ["hitstop", "knockback"])
        self.assertEqual(data["excluded"], ["camera-shake"])
        self.assertFalse(any(e["target"] == "camera-shake" for e in data["links"]))
        self.assertEqual([p["id"] for p in data["components"]][:3], ["hitbox", "active-frames", "hitstop"])
        result = compose.compose("jump buffering and coyote time")
        ids = [p["id"] for p in result["components"]]
        self.assertEqual(ids.count("ground-detection"), 1)
        self.assertLess(ids.index("ground-detection"), ids.index("jump-buffering"))
        self.assertEqual(compose.compose("jump buffering without input buffering")["status"], "conflict")
        with self.assertRaises(ValueError):
            compose.compose("hitstop", exclude=["not-a-term"])

    def test_cross_genre(self):
        for query, key in [
            ("give players a breather after a big fight", "adaptive-pacing"),
            ("guards forget me too quickly", "last-known-position"),
            ("keep some upgrades after I die", "metaprogression"),
        ]:
            self.assertEqual(compose.compose(query)["selected"], [key])

    def test_real_project_integration(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder).resolve()
            (root / "project.godot").write_text('config/features=PackedStringArray("4.3")')
            (root / "player.gd").write_text("extends CharacterBody2D\nvar jump_buffer_ms = 100")
            result = compose.compose("jump buffering", project=root)
            self.assertEqual(result["engine"], "godot")
            self.assertTrue(result["techniques"])
            self.assertIn("player.gd:2", compose.markdown(result))
            self.assertNotIn("jump_buffer_ms", json.dumps(result))
            with self.assertRaises(ValueError):
                compose.compose("jump buffering", project=root, engine="unity")

    def test_redirected_markdown_uses_utf8(self):
        text = subprocess.check_output(
            [sys.executable, "-B", compose.__file__, "landing-recovery"],
            env={**os.environ, "PYTHONIOENCODING": "cp1252"})
        self.assertIn("3 → 2.68", text.decode("utf-8"))

    def test_offline_guide_is_current(self):
        self.assertEqual(build_guide.OUTPUT.read_text(encoding="utf-8"), build_guide.generate(),
                         "Rebuild the guide with python build_guide.py")
