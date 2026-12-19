import tempfile
import unittest
from pathlib import Path

import answer
from test_vocabulary import EVIDENCE, GLOSSARY, write_evidence, write_vocabulary


class AnswerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        terms, games = answer.gamedev.load(answer.gamedev.DATA_DIR)
        cls.catalog = terms, games, answer.gamedev.load_graph(answer.gamedev.DATA_DIR, terms)
        cls.index = answer.gamedev.LookupIndex(terms, games)
        cls.glossary = answer.vocabulary.GlossaryIndex(answer.vocabulary.load(), terms)
        cls.profiles = answer.profiles.load()

    def lookup(self, query, engine=None, path=None):
        return answer.answer(query, engine, path, catalog=self.catalog, index=self.index,
                             glossary=self.glossary, profile_rows=self.profiles)

    def test_teach_atmospheric_fog_without_proposing_team_vision(self):
        result = self.lookup("Hey I want fog in my game")
        self.assertEqual(result["lesson"]["path"], "labs/fog.html")
        self.assertEqual(result["reviewed"], [])
        self.assertEqual([item["title"] for item in result["intent"]["options"]],
                         ["Distance fog", "Height fog", "Local fog volume", "Volumetric fog"])
        self.assertIn("labs/fog.html", answer.markdown(result))
        self.assertNotIn("Fog of war", answer.markdown(result))
        war = self.lookup("Fog of war")
        self.assertNotIn("lesson", war)
        self.assertEqual(war["reviewed"][0]["id"], "fog-of-war")
        self.assertNotIn("lesson", self.lookup("What is Portal 2?"))
        low = self.lookup("Add ground mist without volumetrics")
        self.assertEqual(low["intent"]["terms"], ["Height fog"])
        self.assertFalse(low["reviewed"])

    def test_fog_scope_includes_only_requested_effects(self):
        for query in ("map fog", "war fog", "fog on the map", "fog on the world map", "fog not needed",
                      "fog-free", "turn off fog", "fog is not needed in my game", "fog isn't needed", "I want fog removed"):
            result = self.lookup(query)
            self.assertNotIn("lesson", result, query)
            self.assertNotIn("Distance fog", (result.get("intent") or {}).get("terms", []))
        for query in ("fog-free", "turn off fog", "fog isn't needed", "I want fog removed"):
            result = self.lookup(query)
            self.assertFalse(result["reviewed"] or result["glossary"], query)
        ground = self.lookup("ground mist without distance fog")
        self.assertNotIn("Distance fog", ground["lesson"]["terms"])
        self.assertEqual(ground["intent"]["terms"], ["Height fog"])
        fog = self.lookup("fog without volumetric fog")
        self.assertEqual(fog["lesson"]["terms"], ["Distance fog", "Height fog", "Local fog volume"])
        for query in ("fog, not height fog", "fog, not fog of war"):
            fog = self.lookup(query)
            self.assertIn("Volumetric fog", fog["lesson"]["terms"])
            self.assertIn("Volumetric fog", fog["intent"]["terms"])

    def test_contrasts_agree_across_intent_glossary_and_launcher(self):
        for query, veto in (("fog instead of distance fog", "Distance fog"),
                            ("fog rather than height fog", "Height fog"),
                            ("ground mist instead of volumetric fog", "Volumetric fog")):
            result = self.lookup(query)
            self.assertEqual(result["lesson"], answer.lessons.recommend(query))
            self.assertNotIn(veto, result["lesson"]["terms"])
            self.assertIn(veto, result["intent"]["excluded_terms"])
            for names in (result["intent"]["terms"], [row["term"] for row in result["glossary"]],
                          [row["title"] for row in result["intent"]["options"]]):
                self.assertTrue(names, query)
                self.assertNotIn(veto, names)
        self.assertEqual(self.lookup("I don\u2019t want fog, just god rays")["lesson"]["id"], "light-01")
        self.assertEqual(self.lookup("I want a hazy forest")["lesson"]["id"], "fog")

    def test_removal_cannot_leave_a_modifier_for_fuzzy_lookup(self):
        for query in ("I want fog to be removed", "Fog should not be in my game",
                      "I want volumetric fog removed", "Turn off the volumetric fog",
                      "The dense ground mist needs to be disabled", "Fog shouldn't appear here"):
            with self.subTest(query=query):
                self.assertIsNone(answer.lessons.recommend(query))
                result = self.lookup(query)
                self.assertEqual(result["query"], query)
                self.assertNotIn("lesson", result)
                self.assertFalse(result["reviewed"] or result["glossary"] or result["choices"])
                self.assertNotEqual(result["status"], "proposal")

    def test_sequels_and_promoted_names(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = write_vocabulary(Path(tmp), GLOSSARY.replace("Foot IK", "Coyote time"))
            write_evidence(folder, [dict(EVIDENCE, term="Coyote time", game="Portal")])
            second = answer.answer("Portal 2", folder=folder)
            self.assertEqual(second["game"]["title"], "Portal 2")
            self.assertFalse(second["glossary"])
            first = answer.answer("Portal", folder=folder)
            self.assertEqual(first["game"]["title"], "Portal")
            self.assertTrue(first["choices"])
            self.assertEqual(first["glossary"][0]["examples"][0]["game"], "Portal")
            promoted = answer.answer("Coyote time", folder=folder)
            self.assertEqual(promoted["reviewed"][0]["id"], "coyote-time")
            self.assertEqual(promoted["glossary"][0]["examples"][0]["game"], "Portal")

    def test_conversational_titles_preserve_the_edition(self):
        for title in ("Portal", "Portal 2", "The Last of Us", "The Last of Us Part II"):
            direct = self.lookup(title)
            self.assertTrue(direct["glossary"])
            self.assertEqual(direct["status"], "game")
            self.assertEqual(direct["game"]["title"], title)
            for prefix in ("like ", "the game ", "in "):
                with self.subTest(title=title, prefix=prefix):
                    result = self.lookup(prefix + title)
                    self.assertEqual(result["game"], direct["game"])
                    self.assertEqual(result["glossary"], direct["glossary"])
                    for row in result["glossary"]:
                        self.assertIn(title, [e["game"] for e in row["examples"]])

    def test_title_results_are_not_limited_to_suggestions(self):
        kart = self.lookup("SuperTuxKart", "godot")
        self.assertTrue(any("Unreal documentation" in note for note in kart["warnings"]))
        rows = answer.vocabulary.load()
        for title in ("BeamNG.drive", "Fallout 4"):
            expected = {r["term"] for r in rows
                        if any(e["game"] == title for e in r.get("examples", []))}
            self.assertGreater(len(expected), 20 if title == "BeamNG.drive" else 3)
            self.assertEqual({r["term"] for r in self.lookup(title)["glossary"]}, expected)

    def test_graphics_phrases_keep_sourced_glossary_matches(self):
        for query, term in (("How do I add god rays in my forest?", "Light shafts"),
                            ("god rays in my forest", "Light shafts"),
                            ("sunlight through trees", "Light shafts"),
                            ("background blur", "Depth of field"),
                            ("blur the background", "Depth of field")):
            with self.subTest(query=query):
                result = self.lookup(query)
                self.assertFalse(result["choices"])
                self.assertFalse(result["reviewed"])
                self.assertIsNone(result["game"])
                self.assertEqual(result["status"], "glossary")
                self.assertEqual([r["term"] for r in result["glossary"]], [term])
                self.assertTrue(result["glossary"][0]["examples"])

    def test_glossary_evidence_in_term_and_game_answers(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = write_vocabulary(Path(tmp), GLOSSARY)
            write_evidence(folder, [EVIDENCE, dict(EVIDENCE, game="Celeste")])
            for query in ("Foot IK", "hill trek", "Celeste"):
                with self.subTest(query=query):
                    result = answer.answer(query, folder=folder)
                    self.assertEqual(result["status"], "game" if query == "Celeste" else "glossary")
                    self.assertEqual(result["glossary"][0]["term"], "Foot IK")
                    self.assertEqual(len(result["glossary"][0]["examples"]), 2)
                    self.assertFalse(result["reviewed"])
                    if query == "Celeste":
                        self.assertIn("coyote-time", [r["id"] for r in result["choices"]])
                    for value in EVIDENCE.values():
                        self.assertIn(value, answer.markdown(result))
            blank = answer.answer("Foot locking", folder=folder)
            self.assertNotIn("examples", blank["glossary"][0])
            self.assertNotIn(EVIDENCE["game"], answer.markdown(blank))
            write_evidence(folder, [dict(EVIDENCE, url="https://localhost")])
            game = answer.answer("Celeste", folder=folder)
            self.assertEqual(game["status"], "game")
            self.assertEqual(game["glossary"], [])
            self.assertTrue(game["warnings"])

    def test_glossary_needs_no_fabricated_game(self):
        result = self.lookup("My feet float on uneven stairs")
        self.assertEqual(result["glossary"][0]["term"], "Foot IK")
        self.assertEqual(result["candidates"], [])
        self.assertIn("Foot locking", answer.markdown(result))
        self.assertFalse(result["reviewed"])

    def test_source_and_prerequisites(self):
        result = self.lookup("jump just after leaving a ledge", "godot")
        self.assertEqual(result["status"], "proposal")
        self.assertEqual(result["reviewed"][0]["id"], "coyote-time")
        self.assertEqual(result["reviewed"][0]["examples"][0]["title"], "Celeste")
        self.assertTrue(result["brief"]["techniques"])
        self.assertIn("ground-detection", answer.markdown(result))

    def test_pilot_game_and_new_term(self):
        result = self.lookup("FTL: Faster Than Light")
        self.assertEqual(result["status"], "game")
        self.assertIn("tactical-pause", [t["id"] for t in result["choices"]])
        self.assertIn("FTL", answer.markdown(self.lookup("freeze the battle so I can give orders")))

    def test_constraints_and_uncertainty(self):
        result = self.lookup("slow down when I land unless I was running fast or jumped high")
        self.assertEqual(sum(case["brake"] > 0 for case in result["brief"]["cases"]), 1)
        self.assertEqual(self.lookup("slow down when I land a hit")["status"], "clarify")
        self.assertEqual(self.lookup("zzqxplll")["status"], "unknown")
        result = self.lookup("coyote time and jump buffering")
        self.assertEqual(result["brief"]["selected"], ["coyote-time", "jump-buffering"])

    def test_technical_terms_with_local_project(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "project.godot").write_text('config/features=PackedStringArray("4.3")')
            (root / "Scene.tscn").write_text('volumetric_fog_enabled = true')
            result = self.lookup("visible flashlight beam", path=root)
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
            result = self.lookup(query)
            self.assertEqual(result["status"], "clarify")
            self.assertTrue(result["brief"]["questions"])
            self.assertEqual(result["glossary"], [])
        mixed = self.lookup("coyote time and Foot IK")
        self.assertEqual(mixed["brief"]["selected"], ["coyote-time"])
        self.assertEqual([r["term"] for r in mixed["glossary"]], ["Foot IK"])
        self.assertEqual(self.lookup("coyote time with Foot IK")["glossary"], mixed["glossary"])
        choice = self.lookup("coyote time or Foot IK")
        self.assertEqual(choice["status"], "clarify")
        self.assertEqual(choice["choices"][0]["id"], "coyote-time")
        self.assertEqual(choice["glossary"], mixed["glossary"])
        negative = self.lookup("coyote time, remove camera shake")
        self.assertEqual(negative["brief"]["excluded"], ["camera-shake"])
        self.assertEqual(negative["brief"]["selected"], ["coyote-time"])
        for query, expected in (("god rays without bloom", "Light shafts"),
                                ("visible flashlight beam and no bloom", "Volumetric lighting"),
                                ("how do I make a visible flashlight beam?", "Volumetric lighting")):
            self.assertEqual([r["term"] for r in self.lookup(query)["glossary"]], [expected])
        mixed = self.lookup("coyote time and Foot IK without camera shake")
        self.assertEqual(mixed["brief"]["excluded"], ["camera-shake"])
        self.assertEqual(mixed["glossary"][0]["term"], "Foot IK")
        choice = self.lookup("should I use bloom or volumetric fog?")
        self.assertEqual(choice["status"], "clarify")
        self.assertEqual([r["term"] for r in choice["glossary"]], ["Bloom", "Volumetric fog"])

    def test_no_unearned_direct_example(self):
        terms, games = answer.gamedev.load(answer.gamedev.DATA_DIR)
        graph = answer.gamedev.load_graph(answer.gamedev.DATA_DIR, terms)
        camera = next(t for t in terms if t["id"] == "camera-damping")
        camera["examples"] = []
        camera.pop("observations", None)
        result = answer.answer("camera damping", catalog=(terms, games, graph))
        self.assertIn("No direct game example", answer.markdown(result))
        self.assertNotIn("## Observed in games", answer.markdown(result))
