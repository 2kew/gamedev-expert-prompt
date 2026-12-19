"""Exercise intent, catalog composition and rendering together."""
import json
import unittest

import answer
import gamedev
import vocabulary


class DesignAnswerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        terms, games = gamedev.load(gamedev.DATA_DIR)
        cls.catalog = terms, games, gamedev.load_graph(gamedev.DATA_DIR, terms)
        cls.glossary = vocabulary.GlossaryIndex(vocabulary.load(), terms)
        cls.index = gamedev.LookupIndex(terms, games)
        cls.profiles = answer.profiles.load()

    def render(self, query, engine=None):
        result = answer.answer(query, engine, catalog=self.catalog, index=self.index,
                               glossary=self.glossary, profile_rows=self.profiles)
        data = json.loads(json.dumps(result))
        self.assertEqual(data["query"], query)
        return data, answer.markdown(data)

    def test_explicit_mechanics_survive_and_exclusions_reach_the_graph(self):
        query = "Add jump buffering and coyote time and make my landing heavy without losing speed"
        data, md = self.render(query)
        expected = {"jump-buffering", "coyote-time", "landing-recovery"}
        self.assertEqual(data["status"], "proposal")
        self.assertCountEqual(data["intent"]["mechanics"], expected)
        self.assertCountEqual(data["brief"]["selected"], expected)
        self.assertCountEqual([r["id"] for r in data["reviewed"]], expected)
        for key in expected:
            self.assertIn(f"[{key}] (selected)", md)
        self.assertTrue(all(c["contact"] == c["exit"] for c in data["brief"]["cases"]))
        data, md = self.render(query + " or jump buffering")
        self.assertIn("jump-buffering", data["brief"]["excluded"])
        self.assertCountEqual(data["brief"]["selected"], expected - {"jump-buffering"})
        self.assertNotIn("[jump-buffering]", md)
        self.assertNotIn("→ jump-buffering", md)

    def test_protected_memory_and_separate_landing_scope(self):
        query = "Add jump buffering and coyote time and make my landing heavy with no speed loss"
        for suffix in ("", ". Guards should only search where they last saw me, never forget it."):
            data, _ = self.render(query + suffix)
            self.assertIn("landing-recovery", data["brief"]["selected"])
            self.assertTrue(data["brief"]["cases"])
            self.assertTrue(all(c["contact"] == c["exit"] for c in data["brief"]["cases"]))
        data, md = self.render("Guards should never forget the last known position")
        self.assertIn("last-known-position", data["brief"]["selected"])
        self.assertNotIn("last-known-position", data["brief"]["excluded"])
        self.assertIn("Retain the point", md)

    def test_filler_words_preserve_game_scope(self):
        title = "Indoor Soccer (set 1)"
        result, _ = self.render("show me " + title)
        self.assertTrue(result["glossary"])
        for row in result["glossary"]:
            self.assertEqual([e["game"] for e in row["examples"]], [title])

    def test_guard_component_has_only_guard_instructions(self):
        data, md = self.render("Guards should only search where they last saw me, never forget it. "
                               "My camera clips through walls and snaps back around corners.")
        self.assertIn("camera-collision", data["brief"]["selected"])
        guard = next(c for c in data["brief"]["components"] if c["id"] == "last-known-position")
        self.assertIn("Retain the point", guard["rule"])
        self.assertIn("full patrol", " ".join(guard["tests"]))
        self.assertNotIn("camera", str(guard).lower())
        self.assertNotIn("frame rates", str(guard))
        self.assertIn("frame rates", md)
        self.assertIn("Retain the point", md)
        for content in (json.dumps(data).lower(), md.lower()):
            for contradiction in ("clear the point", "clear it", "timer expires", "give up after"):
                self.assertNotIn(contradiction, content)

    def test_braking_cases_are_interruptible(self):
        data, md = self.render("Reduce speed on landing and let me jump immediately")
        self.assertEqual(data["status"], "proposal")
        self.assertEqual(data["brief"]["landing_mode"], "brake")
        self.assertNotIn("deceleration", data["brief"]["excluded"])
        self.assertEqual(len(data["brief"]["cases"]), 4)
        for case in data["brief"]["cases"]:
            self.assertGreater(case["brake"], 0)
            self.assertLess(case["exit"], case["contact"])
        self.assertIn("interrupt recovery immediately", md)
        self.assertIn("[deceleration] (prerequisite)", md)
        self.assertNotIn("unchanged speed", md)

    def test_weightless_goal_does_not_recommend_hitstop(self):
        data, md = self.render("Make my hits feel weightless without screen shake", "unity")
        self.assertEqual(data["status"], "clarify")
        self.assertFalse(data["reviewed"])
        self.assertFalse(data.get("engine_guidance"))
        self.assertIn("Open question", md)
        self.assertNotIn("Hitstop", md)
        self.assertNotIn("Give a confirmed strike weight", md)
        data, md = self.render("My hits feel weightless without screen shake")
        self.assertEqual(data["brief"]["selected"], ["hitstop"])
        self.assertIn("## Hitstop", md)
        self.assertNotIn("[camera-shake]", md)

    def test_lighting_vetoes_cover_glossary_and_engine_fallbacks(self):
        for engine in gamedev.ENGINES:
            with self.subTest(engine=engine):
                data, md = self.render("Sunlight in mist through trees without translucent geometry", engine)
                self.assertIn("Shadowed mist", md)
                for content in (json.dumps(data).lower(), md.lower()):
                    self.assertNotIn("translucent strips", content)
                    self.assertNotIn("beam mesh", content)
                data, md = self.render("Sunlight in mist through trees without volumetric lighting "
                                       "and add camera damping", engine)
                self.assertIn("Authored shafts", md)
                self.assertEqual([g["domain"] for g in data["engine_guidance"]], ["camera"])
                for content in (json.dumps(data).lower(), md.lower()):
                    self.assertNotIn("try shadowed volumetric lighting", content)
                    self.assertNotIn("volume ray marching", content)
                    self.assertNotIn("accumulate light along view rays", content)
        # Filtering a design must leave the shared catalog available for later lookups.
        plain, md = self.render("Light shafts")
        self.assertIn("note", plain["glossary"][0])
        self.assertIn("Volume ray marching", md)

    def test_dialogue_music_veto_survives_design_and_ordinary_lookup(self):
        for query in ("Keep dialogue clear over music but don’t lower the score",
                      "Keep dialogue clear over music but don't lower the music",
                      "Make lines clear over music but don't lower the music"):
            with self.subTest(query=query):
                data, md = self.render(query, "godot")
                self.assertEqual(data["status"], "clarify")
                if "intent" in data:
                    self.assertIn("audio-ducking", data["intent"]["excluded_mechanics"])
                else:
                    self.assertIn("audio-ducking", data["brief"]["excluded"])
                for content in (json.dumps(data).lower(), md.lower()):
                    self.assertNotIn("audio ducking", content)
                    self.assertNotIn("lower music", content)
                    self.assertNotIn("compressor on music", content)
        data, md = self.render("Keep dialogue clear over music but don't lower effects")
        self.assertEqual(data["brief"]["selected"], ["audio-ducking"])
        self.assertIn("## Audio ducking", md)

    def test_unrelated_selection_does_not_resolve_a_blocked_goal(self):
        data, md = self.render("Add coyote time and show sunlight in mist through trees "
                               "without volumetrics or translucent geometry", "godot")
        self.assertEqual(data["status"], "clarify")
        self.assertEqual(data["brief"]["status"], "clarify")
        self.assertEqual(data["brief"]["selected"], ["coyote-time"])
        self.assertIn("[coyote-time] (selected)", md)
        self.assertFalse(data["glossary"])
        self.assertNotIn("Shadowed mist", md)
        self.assertNotIn("Authored shafts", md)
        self.assertIn("Open question", md)
