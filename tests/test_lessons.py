"""Exercise offline recommendations against the shipping Lab registrations."""
import json
from pathlib import Path
import re
import unittest

import lessons


ROOT = Path(__file__).resolve().parents[1]


def registrations():
    """The core scenes use literal IDs. Numbered packs register via a helper."""
    for path in (ROOT / "labs").glob("*.js"):
        source = path.read_text(encoding="utf-8")
        yield from re.findall(r"id:\s*'([^']+)',\s*title:\s*'([^']+)'", source)
        pack = re.search(r"id:\s*'([\w-]+-)'\+String\(n\)\.padStart\(2,'0'\)", source)
        if pack:
            for n, title in re.findall(r"(?:row|experiment)\((\d+),'([^']+)'", source):
                yield pack[1] + n.zfill(2), title


class VisualLessons(unittest.TestCase):
    def test_registered_experiments(self):
        labs = dict(registrations())
        self.assertEqual(len(labs), 105)
        self.assertEqual({item["id"] for item in lessons.guidance()}, set(labs))
        self.assertEqual(set(lessons._LESSONS), set(labs) | {"fog"})
        for key, title in labs.items():
            with self.subTest(key=key):
                row = lessons.by_id(key)
                self.assertEqual(row["title"], title)
                self.assertEqual(row["path"], "labs/index.html?focus=1#" + key)
                self.assertEqual(lessons.recommend(title), row)
                self.assertEqual(lessons.recommend(key), row)

    def test_exact_vocabulary_and_authored_fields(self):
        terms = set(json.loads((ROOT / "vocabulary/cues.json").read_text(encoding="utf-8")))
        for file in (ROOT / "data/terms").glob("*.json"):
            terms.update(t["term"] for t in json.loads(file.read_text(encoding="utf-8")))
        for key, row in lessons._LESSONS.items():
            with self.subTest(key=key):
                self.assertEqual(json.loads(json.dumps(row)), row)
                self.assertEqual(row["id"], key)
                self.assertIsInstance(row["terms"], list)
                self.assertTrue(row["terms"])
                self.assertFalse(set(row["terms"]) - terms)
                for field in ("why", "try"):
                    self.assertGreater(len(row[field].split()), 4)

    def test_guided_fog(self):
        row = lessons.by_id("fog")
        self.assertEqual(row["path"], "labs/fog.html")
        self.assertEqual(lessons.recommend(row["title"]), row)
        for query in ("hey i want fog in my game", "volumetric fog", "Ground FOG!",
                      "atmospheric mist", "local fog volume", "misty forests",
                      "rolling fog", "fog, not fog of war", "a foggy hillside"):
            with self.subTest(query=query):
                self.assertEqual(lessons.recommend(query), row)

    def test_aliases_survive_scope_filters(self):
        for phrase, key in lessons._PHRASES.items():
            with self.subTest(phrase=phrase):
                self.assertEqual(lessons.recommend(phrase), lessons.by_id(key))

    def test_player_language(self):
        cases = {
            "floaty jumps": "movement",
            "give attacks some hit stop": "combat",
            "muffled sound behind walls": "audio",
            "my feet slide when I walk": "motion-11",
            "foot sliding": "motion-11",
            "feet on stairs": "animation",
            "glowing bright objects": "light-16",
            "show me god rays": "light-01",
            "cloth": "dynamics-01",
            "camera": "camera",
            "water": "dynamics-11",
            "shadows": "light-09",
            "a boat wake in the water": "dynamics-16",
            "shimmering textures": "image-07",
            "a brushed metal shader": "surface-07",
            "scatter trees on the terrain": "terrain-11",
            "no fog, just give me god rays": "light-01",
            "I don\u2019t want fog, just god rays": "light-01",
            "I want a hazy forest": "fog",
            "I don't want fog but I want bloom": "light-16",
            "use fog instead of shadows": "fog",
            "fog over water": "fog",
            "atmospheric fog, not enemy vision": "fog",
            "not fog of war, I want ground mist": "fog",
            "motion blur without camera shake": "image-09",
        }
        for query, key in cases.items():
            with self.subTest(query=query):
                self.assertEqual(lessons.recommend(query), lessons.by_id(key))

    def test_no_guess(self):
        for query in ("", "   ", "make it feel good", "give me a map",
                      "better AI", "hide buildings with fog-of-war", "fog of war",
                      "FogOfWar", "fog on the map", "fog not needed", "foggybank", "brain fog", "no fog", "fog off",
                      "avoid fog and mist", "I don\u2019t need volumetric fog",
                      "fog over unexplored territory", "fog on the glass", "fog on the world map",
                      "fog isn't needed", "fog is not needed in my game", "I want fog removed",
                      "anything but fog", "remove the fog", "without god rays",
                      "fog or bloom", "jump scare", "a guard behind a wall",
                      "wave spawning", "fix the inventory", "light-99"):
            with self.subTest(query=query):
                self.assertIsNone(lessons.recommend(query))

    def test_declined_experiments_and_unrelated_jump_physics(self):
        for query in ("reflections without SSR or reflection probes", "reflections without screen-space techniques",
                      "contact shadows without ambient occlusion", "contact shadows",
                      "Make jumps more forgiving but no early or late jumps",
                      "Remember my jump input until I land"):
            with self.subTest(query=query):
                self.assertIsNone(lessons.recommend(query))

    def test_lessons_exclude_unwanted_terms(self):
        self.assertNotIn("Distance fog", lessons.recommend("ground mist without distance fog")["terms"])
        self.assertNotIn("Volumetric lighting", lessons.recommend("fog without volumetrics")["terms"])

    def test_caller_cannot_change_catalog(self):
        self.assertIsNone(lessons.by_id("../fog"))
        row = lessons.recommend("fog")
        row["terms"].clear()
        row["path"] = "elsewhere"
        self.assertTrue(lessons.by_id("fog")["terms"])
        self.assertEqual(lessons.by_id("fog")["path"], "labs/fog.html")
