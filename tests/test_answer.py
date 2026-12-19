import tempfile
import unittest
from pathlib import Path

import answer


class AnswerTests(unittest.TestCase):
    def test_glossary_needs_no_fabricated_game(self):
        result = answer.answer("My feet float on uneven stairs")
        self.assertEqual(result["glossary"][0]["term"], "Foot IK")
        self.assertEqual(result["candidates"], [])
        self.assertIn("Foot locking", answer.markdown(result))
        self.assertFalse(result["reviewed"])

    def test_source_and_prerequisites(self):
        result = answer.answer("jump just after leaving a ledge", "godot")
        self.assertEqual(result["status"], "proposal")
        self.assertEqual(result["reviewed"][0]["id"], "coyote-time")
        self.assertEqual(result["reviewed"][0]["examples"][0]["title"], "Celeste")
        self.assertTrue(result["brief"]["techniques"])
        self.assertIn("ground-detection", answer.markdown(result))

    def test_pilot_game_and_new_term(self):
        result = answer.answer("FTL: Faster Than Light")
        self.assertEqual(result["status"], "game")
        self.assertIn("tactical-pause", [t["id"] for t in result["choices"]])
        self.assertIn("FTL", answer.markdown(answer.answer("freeze the battle so I can give orders")))

    def test_constraints_and_uncertainty(self):
        result = answer.answer("slow down when I land unless I was running fast or jumped high")
        self.assertEqual(sum(case["brake"] > 0 for case in result["brief"]["cases"]), 1)
        self.assertEqual(answer.answer("slow down when I land a hit")["status"], "clarify")
        self.assertEqual(answer.answer("zzqxplll")["status"], "unknown")
        result = answer.answer("coyote time and jump buffering")
        self.assertEqual(result["brief"]["selected"], ["coyote-time", "jump-buffering"])

    def test_technical_terms_with_local_project(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "project.godot").write_text('config/features=PackedStringArray("4.3")')
            (root / "Scene.tscn").write_text('volumetric_fog_enabled = true')
            result = answer.answer("visible flashlight beam", path=root)
            self.assertEqual(result["status"], "glossary")
            self.assertIsNone(result["brief"])
            self.assertEqual(result["engine"], "godot")
            self.assertIn("Scene.tscn:1", answer.markdown(result))
            self.assertIn("Bloom", result["glossary"][0]["note"]["compare"])
            self.assertIn(result["glossary"][0]["note"]["definition"], answer.markdown(result))
            self.assertIn("Light shafts, Bloom, Emissive material", answer.markdown(result))
            self.assertRaises(ValueError, answer.answer, "god rays", "unity", root)
            self.assertRaises(ValueError, answer.answer, "FTL", "unity", root)
            self.assertIn("Unreal documentation", answer.markdown(result))
            self.assertNotIn("player controller", answer.markdown(result))

    def test_exclusions_and_comparisons_do_not_add_suggestions(self):
        for query in ("no bloom", "exclude bloom", "don't add coyote time", "no camera shake",
                      "coyote time or jump buffering"):
            result = answer.answer(query)
            self.assertEqual(result["status"], "clarify")
            self.assertTrue(result["brief"]["questions"])
            self.assertEqual(result["glossary"], [])
        mixed = answer.answer("coyote time and Foot IK")
        self.assertEqual(mixed["brief"]["selected"], ["coyote-time"])
        self.assertEqual([r["term"] for r in mixed["glossary"]], ["Foot IK"])
        self.assertEqual(answer.answer("coyote time with Foot IK")["glossary"], mixed["glossary"])
        choice = answer.answer("coyote time or Foot IK")
        self.assertEqual(choice["status"], "clarify")
        self.assertEqual(choice["choices"][0]["id"], "coyote-time")
        self.assertEqual(choice["glossary"], mixed["glossary"])
        negative = answer.answer("coyote time, remove camera shake")
        self.assertEqual(negative["brief"]["excluded"], ["camera-shake"])
        self.assertEqual(negative["brief"]["selected"], ["coyote-time"])
        for query, expected in (("god rays without bloom", "Light shafts"),
                                ("visible flashlight beam and no bloom", "Volumetric lighting"),
                                ("how do I make a visible flashlight beam?", "Volumetric lighting")):
            self.assertEqual([r["term"] for r in answer.answer(query)["glossary"]], [expected])
        mixed = answer.answer("coyote time and Foot IK without camera shake")
        self.assertEqual(mixed["brief"]["excluded"], ["camera-shake"])
        self.assertEqual(mixed["glossary"][0]["term"], "Foot IK")
        choice = answer.answer("should I use bloom or volumetric fog?")
        self.assertEqual(choice["status"], "clarify")
        self.assertEqual([r["term"] for r in choice["glossary"]], ["Bloom", "Volumetric fog"])

    def test_no_unearned_direct_example(self):
        result = answer.answer("camera damping")
        if result["reviewed"][0]["examples"]:
            self.skipTest("Camera damping has gained a direct game example.")
        self.assertIn("No direct game example", answer.markdown(result))
        self.assertNotIn("## Observed in games", answer.markdown(result))
