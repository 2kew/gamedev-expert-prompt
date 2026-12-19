"""Exercise the pure guide with the same records and decisions the answer layer supplies."""
import copy
import json
import unittest

import gamedev
import intent
import lessons
import teaching
import vocabulary


AAA = "I want better reflections and lighting like a AAA game"
LIGHTS = ["reflections", "shafts", "occlusion", "bounce", "shadows"]


class TeachingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.terms, cls.games = gamedev.load(gamedev.DATA_DIR)
        cls.rows = vocabulary.load()
        cls.mechanics = {item["id"]: item for item in cls.terms}
        cls.glossary = {item["term"]: item for item in cls.rows}

    def guide(self, query, *, selected=(), **result):
        result.setdefault("lesson", lessons.recommend(query))
        return teaching.guide(query, result, self.rows, self.terms, self.games, selected=selected)

    def check_ids(self, guide, expected):
        self.assertIsNotNone(guide)
        self.assertEqual([c["id"] for c in guide["choices"]], expected)
        self.assertTrue(guide["recommended"])
        self.assertLessEqual(set(guide["recommended"]), set(expected))
        self.assertTrue(guide["question"].endswith("?"))
        self.assertEqual(guide["follow_up"].count("?"), 1)
        self.assertEqual(guide, json.loads(json.dumps(guide)))
        for item in guide["choices"]:
            for key in ("id", "term", "outcome", "approach", "tradeoff", "test"):
                self.assertIsInstance(item[key], str)
                self.assertTrue(item[key].strip())
            if "lesson" in item:
                self.assertIsNotNone(lessons.by_id(item["lesson"]))

    def test_broad_lighting_and_exact_sources(self):
        for query in (AAA, "Hey can we get AAA lighting & reflections?", "I just want better lighting and reflections",
                      "Can you make my game's lighting and reflections better?"):
            with self.subTest(query=query):
                result = self.guide(query)
                self.check_ids(result, LIGHTS)
                self.assertEqual(result["recommended"], ["reflections", "bounce"])
                self.assertEqual([c["term"] for c in result["choices"]],
                                 ["Screen space reflections", "Volumetric lighting",
                                  "Ambient occlusion", "Global illumination", "Penumbra"])
                for choice in result["choices"]:
                    evidence = choice["example"]
                    self.assertEqual(set(evidence), {"game", "url", "locator", "observation", "kind"})
                    self.assertTrue(any(evidence.items() <= e.items()
                                        for e in self.glossary[choice["term"]]["examples"]))
                ssr = result["choices"][0]
                self.assertIn("probe", ssr["approach"])
                self.assertIn("off-screen", ssr["tradeoff"])

    def test_specific_and_excluded_lighting(self):
        for query, ids in {
            "lighting": LIGHTS[1:],
            "reflections": ["reflections"],
            "yes let's do ambient occlusion": ["occlusion"],
            "yes let’s do ambulant occlusion": ["occlusion"],
            "volumetric lighting": ["shafts"],
            "bounce lighting": ["bounce"],
            "contact shadows": ["contact-shadows"],
            "reflections without screen-space techniques": ["reflection-probe"],
            "soft shadows": ["shadows"],
            "better lighting but no ambient occlusion or shadows": ["shafts", "bounce"],
            "lighting without volumetric lighting": ["occlusion", "bounce", "shadows"],
            "lighting and reflections without fog, shadows or SSR": ["occlusion", "bounce"],
            "I want reflections instead of lighting": ["reflections"],
            "reflections and lighting with shadows off": LIGHTS[:-1],
            "no shadows, just reflections": ["reflections"],
        }.items():
            with self.subTest(query=query):
                self.check_ids(self.guide(query), ids)
        contact = self.guide("contact shadows")["choices"][0]
        self.assertEqual(contact["term"], "Contact shadows")
        self.assertIn(contact["example"]["game"], [e["game"] for e in self.glossary["Contact shadows"]["examples"]])
        constrained = self.guide("reflections without reflection probes")
        self.check_ids(constrained, ["reflections"])
        self.assertNotIn("probe", json.dumps(constrained).lower())
        self.check_ids(self.guide("reflections without SSR"), ["reflection-probe"])
        no_rays = self.guide("better lighting without ray tracing")
        self.check_ids(no_rays, LIGHTS[1:])
        self.assertNotIn("ray tracing", json.dumps(no_rays).lower())
        self.assertIsNone(self.guide("ambient occlusion", intent={"excluded_terms": ["Ambient occlusion"]}))

    def test_selection_is_scoped_ordered_and_stateless(self):
        result = self.guide(AAA, selected=["shadows", "occlusion"])
        self.check_ids(result, ["occlusion", "shadows"])
        self.assertEqual(result["selected"], ["occlusion", "shadows"])
        self.assertEqual(result["recommended"], result["selected"])
        one = self.guide(AAA, selected=["occlusion"])
        self.check_ids(one, ["occlusion"])
        self.assertNotEqual(one["follow_up"], self.guide(AAA)["follow_up"])
        one["choices"][0]["example"].clear()
        one["choices"][0]["outcome"] = "changed"
        fresh = self.guide(AAA)
        self.check_ids(fresh, LIGHTS)
        self.assertNotIn("selected", fresh)
        self.assertNotEqual(fresh["choices"][2]["outcome"], "changed")
        self.assertTrue(fresh["choices"][2]["example"])
        for ids in (["buffer"], ["occlusion", "unknown"], ["bounce", "bounce"], [None],
                    [""], None, {"bounce"}, "occlusion"):
            with self.subTest(ids=ids), self.assertRaises(ValueError):
                self.guide(AAA, selected=ids)
        with self.assertRaises(ValueError):
            self.guide("lighting without shadows", selected=["shadows"])
        with self.assertRaises(ValueError):
            self.guide("zzqxx", selected=["bounce"])

    def test_atmosphere_uses_scoped_options(self):
        for query, ids in (("I want fog", ["distance", "height", "local", "shafts"]),
                           ("fog without volumetrics", ["distance", "height", "local"]),
                           ("height fog", ["height"]), ("local fog volume", ["local"]),
                           ("fog instead of distance fog", ["height", "local", "shafts"])):
            with self.subTest(query=query):
                design = intent.analyze(query, self.rows, self.terms)
                original = copy.deepcopy(design)
                guide = self.guide(query, intent=design)
                self.check_ids(guide, ids)
                self.assertEqual(design, original)
                for choice, option in zip(guide["choices"], design["options"]):
                    self.assertEqual(choice["approach"], option["approach"])
                    self.assertEqual(choice["tradeoff"], option["tradeoff"])
                    self.assertEqual(choice["term"], option["title"])
                    if query == "I want fog":
                        self.assertEqual(choice["lesson"], "fog")
        mixed = "I want heavy landings that keep momentum and fog"
        result = self.guide(mixed, intent=intent.analyze(mixed, self.rows, self.terms))
        for choice in result["choices"]:
            self.assertIn("fog", choice["test"])
        query = "god rays without volumetrics"
        design = intent.analyze(query, self.rows, self.terms)
        guide = self.guide(query, intent=design)
        self.check_ids(guide, ["shafts"])
        self.assertEqual(guide["choices"][0]["approach"], design["options"][0]["approach"])
        self.assertNotIn("lesson", guide["choices"][0])

    def test_jump_windows(self):
        broad = self.guide("make jumps more forgiving")
        self.check_ids(broad, ["coyote", "buffer"])
        self.assertIn("after", broad["choices"][0]["outcome"])
        self.assertIn("before landing", broad["choices"][1]["outcome"])
        for query, key in (("coyote time only", "coyote"), ("jump buffering", "buffer"),
                           ("forgiving jumps without coyote time", "buffer"),
                           ("more forgiving jumps but no jump buffer", "coyote"),
                           ("more forgiving jumps but no late jumps", "buffer"),
                           ("more forgiving jumps but no early jumps", "coyote"),
                           ("make jumping more forgiving without buffering", "coyote")):
            with self.subTest(query=query):
                result = self.guide(query)
                self.check_ids(result, [key])
                item = result["choices"][0]
                self.assertIn("Tune", item["approach"])
                self.assertIn("window", item["test"])
                self.assertNotIn("lesson", item)
                self.assertEqual(result["follow_up"],
                                 self.guide("make jumps more forgiving", selected=[key])["follow_up"])

    def test_registered_labs_have_a_path_to_a_decision(self):
        for row in lessons.guidance():
            with self.subTest(key=row["id"]):
                result = self.guide(row["id"])
                self.check_ids(result, [row["id"]])
                card = result["choices"][0]
                self.assertEqual(card["lesson"], row["id"])
                self.assertIn(card["term"], lessons.by_id(row["id"])["terms"])
                self.assertEqual(card["test"], row["try"])
        self.assertEqual(self.guide("blurry reflections")["choices"][0]["lesson"], "surface-03")
        self.assertEqual(self.guide("jagged shadows")["choices"][0]["lesson"], "light-11")

    def test_direct_records_and_no_neighbor_example(self):
        dash = self.mechanics["dash"]
        guide = self.guide("add a dash", reviewed=[{"id": "dash", "term": dash["term"]}])
        self.check_ids(guide, ["dash"])
        self.assertEqual(guide["choices"][0]["approach"], dash["implementation"])
        self.assertEqual(guide["choices"][0]["tradeoff"], dash["tradeoff"])
        row = self.glossary["Reflection probe"]
        self.check_ids(self.guide("reflection probe", glossary=[row]), ["reflection-probe"])
        t = dict(self.mechanics["camera-damping"], examples=[])
        result = {"lesson": lessons.recommend("camera damping"),
                  "reviewed": [{"id": t["id"], "term": t["term"], "related_example": {"game": "Other"}}]}
        guide = teaching.guide("camera damping", result, [], [t], self.games)
        self.assertNotIn("example", guide["choices"][0])

    def test_no_guess_or_contradiction(self):
        for query in ("", "I want better AAA gameplay", "make it feel good", "fog of war", "fog on the map",
                      "fog removed", "disable fog", "no fog", "I don't want reflections", "no ambient occlusion",
                      "turn off shadows", "no coyote time", "jump buffering or coyote time",
                      "fog or bloom", "jump scare", "avoid jump buffering and coyote time",
                      "audio reflections", "let enemies hide in shadows"):
            with self.subTest(query=query):
                self.assertIsNone(self.guide(query))
        for extra in (dict(status="profile"), dict(game={"title": "Example"}), dict(game_choices=["A", "B"]),
                      dict(brief={"conflicts": ["incompatible"]}), dict(architecture={"conflicts": ["incompatible"]})):
            self.assertIsNone(self.guide("lighting", **extra))
        self.assertIsNone(self.guide("make it better", reviewed=[self.mechanics["dash"]]))
