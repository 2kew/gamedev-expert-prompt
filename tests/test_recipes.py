"""Recipe contracts against the shipped vocabulary and reviewed catalog."""
import json
import unittest

import gamedev
import recipes
import vocabulary


GOALS = {
    "forgiving-platforming": "Let me jump just after stepping off the ledge",
    "weighty-melee": "My hammer swings have no weight",
    "searching-enemies": "Guards should look for me without knowing where I went",
    "cinematic-interiors": "How can I make the light in a dark hallway feel cinematic?",
    "satisfying-loot": "I keep getting junk drops that I can't use",
    "living-settlements": "Make the village feel lived in",
    "dodge-roll": "Let me tumble through bullets",
    "camera-feel": "The view jerks when it follows me",
    "balanced-economy": "Players earn too much gold and have nothing to spend it on",
    "clear-dialogue": "Music drowns out the voices",
    "short-retries": "I spend too long backtracking after death",
    "remembered-choices": "NPCs should remember my choices",
}


class RecipeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.terms, cls.games = gamedev.load(gamedev.DATA_DIR)
        cls.rows = vocabulary.load()
        cls.catalog = (cls.rows, cls.terms, cls.games)
        cls.records = recipes.all_recipes(*cls.catalog)

    def ids(self, query, **options):
        return [r["id"] for r in recipes.recommend(query, *self.catalog, **options)]

    def test_complete_and_serializable(self):
        self.assertEqual(self.records, json.loads(json.dumps(self.records)))
        self.assertCountEqual([r["id"] for r in self.records], GOALS)
        for recipe in self.records:
            with self.subTest(recipe=recipe["id"]):
                self.assertRegex(recipe["id"], r"^[a-z0-9]+(-[a-z0-9]+)*$")
                self.assertEqual(recipe["kind"], "proposal")
                self.assertNotIn("game", recipe)
                self.assertNotIn("examples", recipe)
                for key in ("decisions", "interactions", "alternatives", "risks", "tuning", "tests"):
                    self.assertTrue(recipe[key])
                    self.assertTrue(all(isinstance(x, str) and x.strip() for x in recipe[key]))
                for key in ("decisions", "interactions", "tests"):
                    self.assertGreaterEqual(len(set(recipe[key])), 2)
                self.assertGreaterEqual(len({p["term"] for p in recipe["components"]}), 3)
                self.assertEqual(self.ids(recipe["title"]), [recipe["id"]])
                self.assertEqual(self.ids(recipe["id"]), [recipe["id"]])

    def test_sources_belong_to_the_exact_component(self):
        reviewed = {t["term"]: t for t in self.terms}
        glossary = {r["term"]: r for r in self.rows if "definition" in r}
        for recipe in self.records:
            with self.subTest(recipe=recipe["id"]):
                count = 0
                for part in recipe["components"]:
                    name = part["term"]
                    self.assertTrue(part["role"])
                    self.assertTrue(name in reviewed or name in glossary, name)
                    actual = list(glossary.get(name, {}).get("examples", []))
                    if name in reviewed:
                        term = reviewed[name]
                        self.assertEqual(term["id"], part["id"])
                        actual.extend(dict(game=self.games[key]["title"], **item)
                                      for key, item in term.get("observations", {}).items()
                                      if key in term["examples"])
                    for example in part["examples"]:
                        self.assertEqual(set(example), {"game", "url", "locator", "kind", "reviewed", "observation"})
                        self.assertTrue(example["url"].startswith("https://"))
                        self.assertTrue(any(example.items() <= item.items() for item in actual), name)
                        count += 1
                self.assertEqual(count, 2)

    def test_natural_requests(self):
        for key, query in GOALS.items():
            with self.subTest(query=query):
                self.assertEqual(self.ids(query), [key])
        self.assertEqual(self.ids("economy"), ["balanced-economy"])
        self.assertEqual(self.ids("Make the hits feel heavier without camera shake"), ["weighty-melee"])
        self.assertEqual(self.ids("How can I make a dodge roll like in Dead Cells?"), ["dodge-roll"])
        self.assertEqual(self.ids("I want forgiving platforming like Celeste"), ["forgiving-platforming"])
        self.assertEqual(self.ids("The camera feels bad"), ["camera-feel"])
        self.assertEqual(self.ids("Make combat weighty but keep the camera still"), ["weighty-melee"])
        self.assertEqual(self.ids("AAA lighting in my kitchen"), ["cinematic-interiors"])
        self.assertEqual(self.ids("Make heavy melee with camera shake disabled"), ["weighty-melee"])
        self.assertEqual(self.ids("Make attacks fast so loot feels satisfying"), ["satisfying-loot"])
        self.assertEqual(self.ids("Dodge roll with stamina not required"), [])

    def test_melee_requires_a_related_impact_cue(self):
        self.assertEqual(self.ids("The heavy crate hits the ground"), [])
        self.assertEqual(self.ids("Add satisfying loot after every attack"), ["satisfying-loot"])
        self.assertEqual(self.ids("Heavy crate during combat"), [])
        self.assertEqual(self.ids("Combat should be fast. Add satisfying loot."), ["satisfying-loot"])
        self.assertEqual(self.ids("Fast sword swings and satisfying loot"), ["satisfying-loot"])
        self.assertEqual(self.ids("Combat should feel heavy. Add satisfying loot."),
                         ["weighty-melee", "satisfying-loot"])
        self.assertEqual(self.ids("Heavy punches during combat"), ["weighty-melee"])

    def test_constraints_apply_to_the_entire_recipe(self):
        for query in (
            "Heavy melee without hitboxes", "Dodge roll without perfect dodges",
            "Heavy melee, hitstop must not be used",
            "I want forgiving platforming but no coyote time",
            "Tight jumps without jump cut",
            "Don't give me jump buffering, but make platforming precise",
            "Weighty melee without hit stop", "Heavy punches, no shake or freeze",
            "Heavy melee but don\u2019t freeze time", "Weighty melee with hitstop off",
            "Make my punches heavier but keep time moving",
            "Make my attacks feel weightless", "Make heavy hits but turn off hit reactions",
            "Enemies should search but never forget the last known position",
            "Cinematic interiors except for global illumination",
            "Cinematic interior lighting without auto exposure",
            "Satisfying loot with no pity system", "Living settlements without a day and night cycle",
            "Dodge roll without i-frames", "Dodge roll with immunity disabled",
            "Camera feel without camera lead", "Balanced economy excluding resource sinks",
            "Make dialogue clear over music but don't lower the music",
            "Avoid dodge rolls", "No forgiving platforming or weighty combat",
        ):
            with self.subTest(query=query):
                self.assertEqual(self.ids(query), [])

    def test_stamina_constraints_preserve_other_goals(self):
        for constraint in ("with zero cost", "costs nothing", "at 0 cost",
                           "costs 0 stamina", "with a stamina cost of zero", ", stamina should not be required",
                           "without stamina", "with stamina disabled", "with stamina not needed",
                           "with zero stamina cost", "with 0 stamina cost", "with 0.0 stamina cost"):
            query = "Dodge roll " + constraint
            with self.subTest(query=query):
                self.assertEqual(self.ids(query), [])
                self.assertEqual(self.ids(query + ", but add satisfying loot"), ["satisfying-loot"])
        self.assertEqual(self.ids("Dodge roll with 10 stamina cost"), ["dodge-roll"])
        self.assertEqual(self.ids("Dodge roll with 1.0 stamina cost"), ["dodge-roll"])
        self.assertEqual(self.ids("Dodge roll with a stamina cost of 0.5"), ["dodge-roll"])

    def test_misses_choices_and_reference_questions(self):
        for query in (
            "", "GPU frame time", "roll dice", "camera", "guards", "turn-based action economy", "kitchen",
            "Make jump cuts more precise", "Make jump scares more forgiving",
            "Dodge rolls or forgiving jumps?", "Compare smart loot and satisfying loot",
            "How do dodge rolls work in Enter the Gungeon?",
            "What makes Celeste's platforming forgiving?",
            "Explain the camera feel in SuperTux",
            "Explain Celeste's forgiving jumps", "How do I get satisfying loot in Diablo III?",
            "How can I roll through bullets in Enter the Gungeon?",
            "Which games have satisfying loot?", "Dead Cells dodge roll",
            "How does Diablo III implement satisfying loot?",
        ):
            with self.subTest(query=query):
                self.assertEqual(self.ids(query), [])

    def test_limits_and_caller_isolation(self):
        query = "Forgiving platforming, weighty melee, camera feel and satisfying loot"
        self.assertEqual(len(self.ids(query)), 3)
        self.assertEqual(len(self.ids(query, limit=5)), 4)
        self.assertEqual(len(self.ids(query, limit=1)), 1)
        self.assertEqual(self.ids(query, limit=0), [])
        self.assertEqual(self.ids(query, limit=-1), [])
        result = recipes.all_recipes(*self.catalog)
        result[0]["components"].clear()
        result[-1]["tests"].append("changed")
        self.assertEqual(recipes.all_recipes(*self.catalog), self.records)

    def test_partial_catalog_and_missing_scoped_evidence(self):
        terms = [t for t in self.terms if t["id"] != "coyote-time"]
        self.assertFalse(recipes.recommend("Forgiving jumps", self.rows, terms, self.games))
        self.assertFalse(recipes.recommend("Cinematic interiors", [], terms, self.games))
        self.assertFalse(recipes.all_recipes([], [], {}))
        terms = [dict(t, observations={}) for t in self.terms]
        self.assertFalse(recipes.recommend("Forgiving jumps", [], terms, self.games))
        self.assertFalse(recipes.recommend("Forgiving jumps", self.rows, self.terms, {}))
        result = recipes.recommend("Forgiving jumps", [], self.terms, self.games)
        self.assertTrue(result)
        self.assertFalse(result[0]["components"][0]["examples"])


if __name__ == "__main__":
    unittest.main()
