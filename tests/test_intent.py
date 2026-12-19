import json
import unittest

import gamedev
import intent
import vocabulary


class IntentTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.terms, _ = gamedev.load(gamedev.DATA_DIR)
        cls.rows = vocabulary.load()

    def analyze(self, query):
        plan = intent.analyze(query, self.rows, self.terms)
        self.assertEqual(json.loads(json.dumps(plan)), plan)
        self.assertEqual(plan, intent.analyze(query, self.rows, self.terms))
        self.assertTrue(plan["matched"], query)
        self.assertTrue(plan["requirements"])
        self.assertFalse(set(plan["terms"]) & set(plan["excluded_terms"]))
        self.assertFalse(set(plan["mechanics"]) & set(plan["excluded_mechanics"]))
        if not plan["questions"]:
            self.assertTrue(plan["options"])
            self.assertTrue(plan["checks"])
        for option in plan["options"]:
            self.assertEqual(set(option), {"title", "approach", "tradeoff"})
            self.assertTrue(all(option.values()))
        return plan

    def test_landing_preserves_control_and_separates_exception_from_jump(self):
        for query in [
            "Make the landing feel heavy, but keep my momentum, skip wall jumps, and let me jump again immediately",
            "Land heavily without losing speed except after a wall-jump and allow an instant re-jump",
            "Land heavily without losing speed except after a wall-jump and allow an instant rejump",
            "Let me jump again right away and keep my speed on a heavy landing, but not wall jumps",
        ]:
            with self.subTest(query=query):
                plan = self.analyze(query)
                self.assertEqual(plan["landing_mode"], "pose")
                self.assertEqual(plan["mechanics"], ["landing-recovery"])
                self.assertIn("Transition interruption", plan["terms"])
                self.assertEqual(plan["excluded_mechanics"], ["deceleration"])
                self.assertIn("wall jumps", " ".join(plan["exceptions"]))
                self.assertIn("contact tick", " ".join(plan["requirements"]))
                self.assertIn("exit speed", " ".join(plan["checks"]))
                self.assertFalse(plan["questions"])

    def test_landing_conflict_needs_clarification(self):
        plan = self.analyze("Make landing heavy, keep my momentum and slow me down")
        self.assertTrue(plan["questions"])
        self.assertIsNone(plan["landing_mode"])
        self.assertFalse(plan["mechanics"])

    def test_named_mechanics_survive_a_design_match_but_vetoes_do_not(self):
        plan = self.analyze("Add jump buffering and coyote time and make my landing heavy without losing speed")
        self.assertCountEqual(plan["mechanics"], ["landing-recovery", "coyote-time", "jump-buffering"])
        self.assertEqual(plan["landing_mode"], "pose")
        plan = self.analyze("Give me ledge grace and a heavy landing without losing speed or jump buffering, "
                            "and add Foot IK")
        self.assertCountEqual(plan["mechanics"], ["landing-recovery", "coyote-time"])
        self.assertIn("jump-buffering", plan["excluded_mechanics"])
        self.assertIn("Foot IK", plan["terms"])

    def test_positive_braking_and_jump_interruption_are_compatible(self):
        for wording in ("Reduce speed on landing", "Make landings heavy and reduce my speed",
                        "Brake on touchdown", "Lose some momentum on landing"):
            with self.subTest(wording=wording):
                plan = self.analyze(wording + " and let me jump immediately")
                self.assertEqual(plan["landing_mode"], "brake")
                self.assertIn("Transition interruption", plan["terms"])
                self.assertNotIn("deceleration", plan["excluded_mechanics"])
                self.assertFalse(plan["questions"])
        plan = self.analyze("Reduce speed on landing but keep all my momentum and let me jump immediately")
        self.assertTrue(plan["questions"])
        self.assertIsNone(plan["landing_mode"])

    def test_vetoes_cover_neighbors_without_blocking_the_legal_jump(self):
        plan = self.analyze("Make my landing heavy, keep my momentum, allow me to jump again "
                            "immediately but don't use jump buffering")
        self.assertEqual(plan["mechanics"], ["landing-recovery"])
        self.assertIn("jump-buffering", plan["excluded_mechanics"])
        self.assertIn("Transition interruption", plan["terms"])
        self.assertFalse(plan["questions"])

    def test_flashlight_respects_coordinated_negation(self):
        plan = self.analyze("I want my flashlight beam to show up in the dust, "
                            "but don’t make the bulb glow or wash out the room")
        self.assertEqual(plan["terms"], ["Volumetric lighting"])
        self.assertEqual(plan["excluded_terms"], ["Bloom", "Emissive material"])
        self.assertIn("wash out the room", " ".join(plan["exclusions"]))
        self.assertFalse(plan["mechanics"])
        self.assertIn("outside the cone", " ".join(plan["checks"]))
        self.assertIn("Bulb brightness", " ".join(plan["checks"]))
        self.assertEqual(len(plan["options"]), 2)

    def test_lighting_respects_technique_exclusions(self):
        plan = self.analyze("Visible flashlight beam in dusty air without volumetric lighting")
        self.assertNotIn("Volumetric lighting", plan["terms"])
        self.assertEqual([option["title"] for option in plan["options"]], ["Shaped beam"])

    def test_mist_and_light_are_distinct(self):
        plan = self.analyze("Sunlight coming through the trees in a misty forest")
        self.assertEqual(plan["terms"], ["Light shafts", "Volumetric fog"])
        self.assertFalse(plan["mechanics"])
        plan = self.analyze("Sunlight in mist through trees without translucent geometry")
        self.assertEqual([x["title"] for x in plan["options"]], ["Shadowed mist"])
        plan = self.analyze("Sunlight in mist through trees without translucent geometry or volumetrics")
        self.assertTrue(plan["questions"])
        self.assertFalse(plan["terms"])

    def test_look_limits_effects_and_offers_surface_alternative(self):
        query = "My game looks too clean and artificial, I want it more atmospheric cinematic and slightly gritty"
        self.assertEqual(self.analyze(query)["terms"], ["Color grading", "Aerial perspective", "Film grain"])
        plan = self.analyze(query + ", no film grain or fog")
        self.assertEqual(plan["terms"], ["Color grading", "Roughness map"])
        self.assertIn("Film grain", plan["excluded_terms"])
        self.assertNotIn("grain", str(plan["options"]))

    def test_combat_without_shake_does_not_add_landing(self):
        for query in ["Make my hammer hits heavier without camera shake",
                      "No screen shake, please make a hit with my hammer feel weighty",
                      "When I land a hit, give it weight but keep the camera still"]:
            with self.subTest(query=query):
                plan = self.analyze(query)
                self.assertEqual(plan["mechanics"], ["hitstop"])
                self.assertIn("camera-shake", plan["excluded_mechanics"])
                self.assertIn("miss", " ".join(plan["checks"]))
                self.assertIsNone(plan["landing_mode"])
        plan = self.analyze("Make hammer strikes feel heavy without screen shake or freezing time")
        self.assertFalse(plan["mechanics"])
        self.assertIn("hitstop", plan["excluded_mechanics"])
        self.assertNotIn("hold", str(plan["options"]))
        self.assertIn("Sound layering", plan["terms"])

    def test_guard_destination_stops_updating(self):
        plan = self.analyze("Guards should only search where they last saw me, never track me through walls")
        self.assertEqual(plan["mechanics"], ["last-known-position"])
        self.assertEqual(plan["terms"], ["Line of sight"])
        self.assertIn("fixed", " ".join(plan["requirements"]))
        self.assertIn("Reappear", " ".join(plan["checks"]))

    def test_desired_weightlessness_is_distinct_from_a_complaint(self):
        for query in ("Make my hits feel weightless without screen shake", "I want weightless strikes",
                      "My hammer should feel weightless"):
            with self.subTest(query=query):
                plan = self.analyze(query)
                self.assertIn("hitstop", plan["excluded_mechanics"])
                self.assertTrue(plan["questions"])
                self.assertFalse(plan["options"])
        for query in ("My hits feel weightless", "My hits feel weightless without screen shake"):
            self.assertIn("hitstop", self.analyze(query)["mechanics"])

    def test_preserve_guard_memory_after_search(self):
        plan = self.analyze("Guards should search where they last saw me but never forget it")
        self.assertIn("Retain the point", " ".join(plan["requirements"]))
        self.assertIn("full patrol", " ".join(plan["checks"]))
        self.assertTrue(self.analyze("Guards never forget it")["questions"])

    def test_preserve_music_level_instead_of_ducking(self):
        for constraint in ("don’t lower the score", "don't lower the music", "no ducking",
                           "without turning down the soundtrack"):
            with self.subTest(constraint=constraint):
                plan = self.analyze("Keep dialogue clear over music but " + constraint)
                self.assertIn("audio-ducking", plan["excluded_mechanics"])
                self.assertTrue(plan["questions"])
                self.assertFalse(plan["options"])

    def test_combined_animation_audio_and_camera(self):
        plan = self.analyze("My feet float above uneven stairs and slide while planted")
        self.assertEqual(plan["terms"], ["Foot IK", "Foot locking"])
        plan = self.analyze("Make dialogue clear over music, but don't turn down effects")
        self.assertEqual(plan["mechanics"], ["audio-ducking"])
        self.assertIn("Audio bus", plan["terms"])
        plan = self.analyze("My camera clips through walls and snaps back around corners")
        self.assertEqual(plan["mechanics"], ["camera-collision", "camera-damping"])
        plan = self.analyze("Make my hammer hits heavy without shaking the camera, "
                            "and keep dialogue clear over music")
        self.assertEqual(plan["mechanics"], ["hitstop", "audio-ducking"])
        self.assertIn("camera-shake", plan["excluded_mechanics"])

    def test_ordinary_or_uncertain_lookups_are_untouched(self):
        for query in ["Landing recovery", "slow down when I land a hit", "land a plane",
                      "jump just before landing", "slow down on landing unless fast or high",
                      "heavy landing without losing speed unless poisoned", "don't add camera shake",
                      "don't make my hammer hits heavy", "no sunlight through trees in a misty forest",
                      "sunlight through trees", "visible flashlight beam", "Film grain", "Portal 2",
                      "a visible flashlight beam in dust or a glowing lamp", "zzqqx"]:
            with self.subTest(query=query):
                self.assertFalse(intent.analyze(query, self.rows, self.terms)["matched"])

    def test_no_phantom_terms_with_a_custom_catalog(self):
        query = "Sunlight coming through trees in a misty forest"
        self.assertFalse(intent.analyze(query, [], [])["matched"])
        rows = [r for r in self.rows if r["term"] == "Light shafts"]
        self.assertEqual(intent.analyze(query, rows, [])["terms"], ["Light shafts"])
