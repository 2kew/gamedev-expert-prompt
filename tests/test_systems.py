"""Composition contracts, exclusions and offline agent handoff."""
import json
import subprocess
import sys
import unittest
from pathlib import Path

import gamedev
import systems
import vocabulary


SURVIVAL = ("I want a survival game where enemies track my scent, rain washes it away, "
            "and I can distract them with food.")
MAIN = {"scent", "weather", "memory", "decision", "bait", "investigation"}


def ids(result):
    return {m["id"] for m in result["mechanisms"]}


def connections(result):
    return {(link["source"], link["target"]): link for link in result["interactions"]}


class SystemTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.terms, cls.games = gamedev.load(gamedev.DATA_DIR)
        cls.graph = gamedev.load_graph(gamedev.DATA_DIR, cls.terms)
        cls.rows = vocabulary.load()
        cls.designer = systems.SystemDesigner(cls.rows, cls.terms, cls.graph, cls.games)

    def test_end_to_end(self):
        result = json.loads(json.dumps(self.designer.design(SURVIVAL)))
        self.assertEqual(result["status"], "proposal")
        self.assertEqual(result["query"], SURVIVAL)
        self.assertTrue(result["matched"] and result["compound"] and result["specialized"])
        self.assertSetEqual(ids(result), MAIN)
        parts = {p["id"]: p for p in result["mechanisms"]}
        links = connections(result)
        self.assertIn("shelter", links["weather", "scent"]["rule"])
        self.assertIn("threshold", links["scent", "memory"]["rule"])
        self.assertIn("strong", links["bait", "decision"]["test"])
        self.assertIn("unreachable", links["decision", "investigation"]["rule"])
        self.assertEqual(set(parts["memory"]["requires"]), {"scent", "bait"})
        self.assertIn("Scent trail", {r["term"] for r in parts["scent"]["sources"]})
        self.assertIn("Utility AI", {r["term"] for r in parts["decision"]["sources"]})
        self.assertIn("Pathfinding", {r["term"] for r in parts["investigation"]["sources"]})
        self.assertGreater(len(result["tests"]), len(parts))
        for p in parts.values():
            for field in ("owner", "trigger", "inputs", "outputs", "state", "rule", "edge_case",
                          "tradeoff", "alternative", "test", "sources", "reason"):
                self.assertTrue(p[field], (p["id"], field))
            for ref in p["sources"]:
                if ref["kind"] == "observation":
                    self.assertTrue(ref["url"].startswith("https://"))
                    self.assertTrue(ref["locator"] and ref["observation"] and ref["evidence_kind"])
        self.assert_contracts(result)

    def assert_contracts(self, result):
        parts = {p["id"]: p for p in result["mechanisms"]}
        built = set()
        for phase in result["phases"]:
            for key in phase["mechanisms"]:
                self.assertLessEqual(set(parts[key]["requires"]), built)
                self.assertIn(parts[key]["test"], phase["tests"])
            built.update(phase["mechanisms"])
        self.assertEqual(built, set(parts))
        for link in result["interactions"]:
            source, target = parts[link["source"]], parts[link["target"]]
            self.assertIn(link["event"], source["outputs"])
            self.assertIn(link["test"], result["tests"])
            if link["kind"] != "interacts":
                self.assertIn(link["event"], target["inputs"])
                self.assertIn(source["id"], target["requires"])

    def test_paraphrases(self):
        for prompt in (
            "Hounds follow where I walked. Rain wipes my trail and I toss steaks to lure them.",
            "Wolves follow my smell, storms erase the trail and throwing meat leads them away.",
            "Use bait to distract guards. Downpours weaken the odor they track.",
            "Hounds hunt by smell. When it rains the scent fades. Food can draw them off.",
        ):
            with self.subTest(prompt=prompt):
                result = self.designer.design(prompt)
                self.assertSetEqual(ids(result), MAIN)
                self.assertEqual(result["status"], "proposal")

    def test_independent_combinations(self):
        for prompt, expected in (
            ("Rain waters crops, harvests fill inventory and market prices react.",
             [("weather", "farming"), ("farming", "inventory"), ("inventory", "market")]),
            ("Craft gear with inventory in online co-op, save progress between sessions.",
             [("online", "inventory"), ("inventory", "crafting"), ("crafting", "save")]),
            ("Let designers edit branching dialogue that unlocks quests with loot.",
             [("authoring", "dialogue"), ("dialogue", "quest"), ("quest", "loot")]),
            ("Enemies hear footsteps. Muffle sounds through walls and show directional captions for colorblind players.",
             [("noise", "sound"), ("sound", "captions"), ("captions", "access")]),
            ("Show god rays in mist at 60 FPS", [("beam", "fog"), ("fog", "budget")]),
            ("Turn based deckbuilding where waves of enemies drop cards",
             [("turns", "deck"), ("waves", "loot"), ("loot", "deck")]),
            ("Make random dungeons with locked gates and waves of enemies",
             [("dungeon", "locks"), ("dungeon", "waves")]),
            ("Online multiplayer with client-side prediction", [("online", "prediction")]),
            ("Crafting recipes feed production lines and market prices", [("crafting", "production"), ("production", "market")]),
            ("Adaptive music for a rhythm game", [("music", "rhythm")]),
        ):
            with self.subTest(prompt=prompt):
                result = self.designer.design(prompt)
                self.assertEqual(result["status"], "proposal", result["unknowns"])
                self.assertLessEqual(set(expected), set(connections(result)))
                self.assert_contracts(result)

    def test_exclusions_do_not_become_proposed_actions(self):
        result = self.designer.design("Enemies hunt by scent without rain or food distractions. Add inventory.")
        self.assertNotIn("bait", ids(result))
        self.assertNotIn("weather", ids(result))
        self.assertIn("inventory", ids(result))
        self.assertEqual(len(result["exclusions"]), 2)
        self.assertNotIn("LureChanged", json.dumps(result))
        result = self.designer.design("Guards track scent without utility AI.")
        self.assertNotIn("decision", ids(result))
        self.assertEqual(result["status"], "clarify")
        self.assert_contracts(result)
        result = self.designer.design("Guards track scent but no scent tracking.")
        self.assertFalse(result["mechanisms"])
        self.assertTrue(result["conflicts"])
        self.assertEqual(result["status"], "clarify")

    def test_washout_requires_a_trail_subject_or_object(self):
        for target in ("washes away debris", "dilutes a potion", "weakens enemies"):
            result = self.designer.design("Guards follow scent trails in rain that " + target)
            self.assertEqual(result["status"], "clarify")
            self.assertNotIn(("weather", "scent"), connections(result))
        for action in ("scent trails that rain washes away", "scent trails slowly fade in rain", "scent trails are washed away by rain"):
            result = self.designer.design("Guards track scent and " + action)
            self.assertIn(("weather", "scent"), connections(result))

    def test_negative_action_protects_its_object(self):
        for prompt in ("Hounds track my scent but rain must not erase the scent.",
                       "Rain shouldn't wash it away. Hounds track my smell.",
                       "Rain must not wash away my scent."):
            result = self.designer.design(prompt)
            self.assertLessEqual({"scent", "weather"}, ids(result))
            self.assertIn("independent", connections(result)["weather", "scent"]["rule"])
            self.assertNotIn("wash rate", systems.markdown(result))
        result = self.designer.design("Rain should strengthen my scent instead of washing it away.")
        self.assertIn("above one", connections(result)["weather", "scent"]["rule"])
        result = self.designer.design("Enemies follow my smell but no tracking.")
        self.assertNotIn("scent", ids(result))
        self.assertTrue(result["conflicts"])

    def test_literal_entries_preserve_connectives_and_negative_names(self):
        for name in ("No-kill run", "Squash and stretch", "A-star search", "Do not disturb"):
            result = self.designer.design(name)
            self.assertIn(name, [part["term"] for part in result["mechanisms"]])
            self.assertFalse(result["exclusions"])
        alternatives = self.designer.design("I want either deck building or crafting.")
        self.assertEqual(alternatives["status"], "clarify")

    def test_graph_prerequisites(self):
        result = self.designer.design("Jump buffering and coyote time")
        self.assertEqual(ids(result), {"jump-buffering", "coyote-time", "ground-detection", "input-buffering"})
        self.assertFalse(result["specialized"])
        self.assert_contracts(result)
        result = self.designer.design("Hitstop without hitbox")
        self.assertTrue(result["conflicts"])
        self.assertNotIn("hitbox", ids(result))
        self.assertIn("active-frames", ids(result))
        self.assertEqual(result["status"], "clarify")

    def test_partial_catalog_and_unknowns(self):
        result = systems.design(SURVIVAL, [], [], None, {})
        self.assertEqual(ids(result), MAIN)
        self.assertTrue(all(not p["sources"] for p in result["mechanisms"]))
        self.assertEqual(result["status"], "clarify")
        result = systems.design("strange weathering", [{"term": "Strange weathering", "definition": "X"}], [], None, {})
        self.assertFalse(result["matched"])
        self.assertTrue(result["unknowns"])
        result = self.designer.design("Hounds track my scent unless I am underwater. Quux flarps.")
        self.assertIn("unless i am underwater", result["exceptions"])
        self.assertIn("quux flarps", result["unknowns"])
        self.assertEqual(result["status"], "clarify")
        for prompt in ("", "zqwxjm", "the terrain glows"):
            self.assertEqual(self.designer.design(prompt)["status"], "unknown")
        self.assertNotIn("fog", ids(self.designer.design("Fog of war")))

    def test_catalog_anchors_and_reuse(self):
        designer = self.designer
        for spec in systems.MECHANISMS.values():
            for name in spec.terms:
                self.assertTrue(name in designer.terms or name in designer.rows, name)
        self.assertEqual(set(systems.CUES), set(systems.MECHANISMS))
        for pair in systems.CONNECTIONS:
            self.assertLessEqual(set(pair), set(systems.MECHANISMS))
        first = designer.design(SURVIVAL)
        first["mechanisms"][0]["sources"][0]["term"] = "mutated"
        first["interactions"][0]["rule"] = "mutated"
        second = designer.design(SURVIVAL)
        self.assertNotIn("mutated", json.dumps(second))
        self.assertEqual(second, systems.design(SURVIVAL, self.rows, self.terms, self.graph, self.games))

    def test_cli_from_another_folder(self):
        script = Path(systems.__file__).resolve()
        proc = subprocess.run([sys.executable, str(script), SURVIVAL, "--json"], cwd=script.parent / "tests",
                              check=True, capture_output=True, text=True, encoding="utf-8")
        data = json.loads(proc.stdout)
        self.assertEqual(data, self.designer.design(SURVIVAL))
        md = systems.markdown(data)
        for text in ("Build order", "Scent trail", "Interactions", "Acceptance tests", "sheltered", "GoalChanged"):
            self.assertIn(text, md)


if __name__ == "__main__":
    unittest.main()
