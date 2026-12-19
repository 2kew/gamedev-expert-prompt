"""Check the offline atlas both on the published data and incomplete catalogs."""

import json
import tempfile
import unittest
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path

import atlas
import gamedev
import vocabulary


class PublishedAtlas(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows = vocabulary.load()
        cls.terms, _ = gamedev.load(gamedev.DATA_DIR)
        cls.graph = gamedev.load_graph(gamedev.DATA_DIR, cls.terms)
        cls.index = atlas.build(cls.rows, cls.terms, cls.graph)

    def test_complete_catalog_and_distinct_trials(self):
        stats = self.index.stats()
        self.assertEqual(stats["omitted_rule_names"], [])
        self.assertEqual(stats["glossary"], len(self.rows))
        self.assertEqual(stats["mechanics"], len(self.terms))
        self.assertGreater(stats["distinct_authored_pairs"], 500)
        trials = set()
        for row in self.rows:
            node = self.index.describe(row["term"])
            self.assertEqual(node.get("examples"), row.get("examples"))
            self.assertEqual(node.get("note"), row.get("note"))
            if row.get("related"):
                self.assertIn(row["related"], [e["target"] for e in node["links"]])
            for name in row.get("note", {}).get("compare", []):
                self.assertIn(name, [e["target"] for e in node["links"]])
            plan = node.get("trial", node["plan"])
            if "id" in node:
                self.assertIn("trial", node)
                self.assertIn(node["plan"]["kind"], ("worked", "mechanic"))
            if plan["kind"] not in ("experiment", "detailed", "topic"):
                continue
            self.assertTrue(plan["fixed"] and plan["knobs"] and plan["pitfalls"])
            self.assertGreaterEqual(len(plan["steps"]), 3)
            self.assertIn(row["check"], plan["tests"])
            self.assertGreaterEqual(len(plan["tests"]), 2)
            trials.add((tuple(plan["steps"]), tuple(plan["tests"])))
        self.assertGreaterEqual(len(trials), 1198)

    def test_graph_reaches_original_catalog_without_dangling_targets(self):
        names = set(self.index.terms)
        edges = {}
        for name in names:
            edges[name] = set()
            for edge in self.index.describe(name)["links"]:
                self.assertEqual(edge["source"], name)
                self.assertTrue(edge["why"].strip())
                self.assertIn(edge["target"], names)
                self.assertNotEqual(name, edge["target"])
                edges[name].add(edge["target"])
        originals = {r["term"] for r in self.rows if r["source"] in {
            f"vocabulary/{file}.md" for file in ("action", "graphics", "production", "systems", "technology")}}
        self.assertEqual(len(originals), 1198)
        self.assertGreaterEqual(len(self.terms), 99)
        original_mechanics = {term["term"] for file in (gamedev.DATA_DIR / "terms").glob("*.json")
                              if not file.name.startswith("design-")
                              for term in json.loads(file.read_text(encoding="utf-8-sig"))}
        self.assertGreaterEqual(len(original_mechanics), 99)
        core = originals | original_mechanics
        todo, seen = ["Landing recovery"], set()
        while todo:
            name = todo.pop()
            if name not in seen:
                seen.add(name)
                todo.extend((edges[name] & core) - seen)
        self.assertFalse(core - seen)
        todo = list(seen)
        while todo:
            new = edges[todo.pop()] - seen
            seen.update(new)
            todo.extend(new)
        self.assertFalse(names - seen)

    def test_connected_gameplay_mechanics_and_worked_plans(self):
        # Check the gameplay graph in isolation. Glossary comparison links
        # must not hide a disconnected or unillustrated mechanic.
        adjacent = {t["id"]: set() for t in self.terms}
        for source, node in self.graph["nodes"].items():
            for link in node["links"]:
                target = link["target"]
                adjacent[source].add(target)
                adjacent[target].add(source)
        todo, seen = ["landing-recovery"], set()
        while todo:
            key = todo.pop()
            if key not in seen:
                seen.add(key)
                todo.extend(adjacent[key] - seen)
        illustrated = [t for t in self.terms if t["id"] in seen and t["examples"]]
        self.assertGreaterEqual(len(illustrated), 1198)
        worked = [t["plan"] for t in illustrated if "plan" in t]
        self.assertGreaterEqual(len({tuple(plan["steps"]) for plan in worked}), 500)
        for plan in worked:
            self.assertGreaterEqual(len(set(plan["options"])), 2)
            self.assertGreaterEqual(len(set(plan["steps"])), 3)
            self.assertGreaterEqual(len({case["when"] for case in plan["cases"]}), 2)
            self.assertTrue(plan["interrupts"])
            self.assertGreaterEqual(len(set(plan["tests"])), 2)

    def test_growth_is_counted_separately_from_core_trials(self):
        counts = {}
        for row in self.rows:
            if row["source"] not in {"vocabulary/arcade.md", "vocabulary/specialists.md"}:
                continue
            counts[row["source"]] = counts.get(row["source"], 0) + 1
            node = self.index.describe(row["term"])
            plan = node.get("trial", node["plan"])
            self.assertIn(row["implementation"], plan["steps"])
            self.assertIn(row["check"], plan["tests"])
        self.assertGreaterEqual(counts["vocabulary/specialists.md"], 4212)
        self.assertGreaterEqual(counts["vocabulary/arcade.md"], 18)

    def test_trial_measures_the_selected_intervention(self):
        trial = self.index.describe("Sneaking")["plan"]
        self.assertIn("guard reactions", " ".join(trial["tests"]))
        self.assertNotIn("reversal", json.dumps(trial))
        self.assertIn("reduce noise radius", trial["knobs"])

    def test_incoming_requirement_survives_explicit_interaction(self):
        links = self.index.describe("Ground detection")["links"]
        self.assertIn(("required_by", "Coyote time"), [(e["type"], e["target"]) for e in links])

    def test_mechanic_links_and_worked_cases_survive(self):
        ids = {t["id"]: t["term"] for t in self.terms}
        for key, original in self.graph["nodes"].items():
            node = self.index.describe(key)
            links = [(e["type"], e["target"], e["why"]) for e in node["links"]]
            for link in original["links"]:
                self.assertIn((link["type"], ids[link["target"]], link["why"]), links)
        landing = self.index.describe("landing-recovery")
        self.assertEqual(len(landing["plan"]["cases"]), 4)
        self.assertIn("jump", " ".join(landing["plan"]["interrupts"]).lower())
        self.assertEqual(self.index.path("landing lag", "Jump buffering")[0]["type"], "exception")

    def test_directed_rules_and_design_paths(self):
        self.assertEqual(self.index.path("god rays", "Light shafts"), [])
        self.assertEqual(self.index.path("god rays", "Bloom")[0]["type"], "alternative")
        self.assertEqual(self.index.path("Impact speed", "Ground normal")[0]["type"], "requires")
        reverse = self.index.path("Ground normal", "Impact speed")[0]
        self.assertEqual(reverse["type"], "required_by")
        self.assertTrue(reverse["reverse"])
        path = self.index.path("Behavior tree", "Spatial audio")
        self.assertGreater(len(path), 1)
        self.assertEqual(path[0]["source"], "Behavior tree")
        self.assertEqual(path[-1]["target"], "Spatial audio")
        for edge, following in zip(path, path[1:]):
            self.assertEqual(edge["target"], following["source"])
        self.assertIsNone(self.index.path("unknown term here", "unknown term here"))

    def test_specific_interventions_and_no_mutation(self):
        for name, indicator in (("Light shafts", "canopy"), ("Behavior tree", "reservation"),
                                ("Audio occlusion", "direct"), ("Hard landing", "speed")):
            node = self.index.describe(name)
            key = "trial" if "trial" in node else "plan"
            self.assertIn(indicator, json.dumps(node[key]).lower())
            node[key]["steps"].clear()
            self.assertTrue(self.index.describe(name)[key]["steps"])

    def test_cli_json(self):
        stream = StringIO()
        with redirect_stdout(stream):
            self.assertEqual(atlas.main(["path", "god rays", "Volumetric lighting"]), 0)
        self.assertEqual(json.loads(stream.getvalue())[0]["source"], "Light shafts")


class PartialAtlas(unittest.TestCase):
    def test_multiple_mechanic_relations_outrank_neutral_comparison(self):
        terms = [{"id": "one", "term": "First", "related": ["two"]},
                 {"id": "two", "term": "Second", "definition": "Separate state."}]
        links = [{"type": kind, "target": "two", "why": "Specific rationale."}
                 for kind in ("interacts", "exception")]
        index = atlas.build([], terms, {"nodes": {"one": {"links": links}}})
        self.assertEqual([e["type"] for e in index.describe("one")["links"]],
                         ["interacts", "exception"])

    def test_future_topics_and_incomplete_rows(self):
        rows = [{"term": "New topic term", "topic": "Tomorrow", "definition": "Only this row.",
                 "implementation": "Turn the outer ring.", "check": "Count the unlocked doors.",
                 "related": "Unfinished"},
                {"term": "Unfinished", "topic": "Ground movement", "request": "Try a new move."},
                {"term": "Isolated", "topic": "Tomorrow", "request": "Separate idea."}]
        index = atlas.build(rows, [], None)
        plan = index.describe("new topic term")["plan"]
        self.assertEqual(plan["kind"], "fallback")
        self.assertEqual(plan["steps"], ["Turn the outer ring."])
        self.assertEqual(plan["tests"], ["Count the unlocked doors."])
        self.assertEqual(index.describe("Unfinished")["plan"]["steps"], [])
        self.assertEqual(index.path("New topic term", "Unfinished")[0]["type"], "compare")
        self.assertIsNone(index.path("Isolated", "Unfinished"))
        self.assertIsNone(index.describe("absent"))

    def test_promotion_preserves_only_own_evidence_and_omits_missing_rules(self):
        evidence = [{"game": "Example", "observation": "An observed event."}]
        rows = [{"term": "Hard landing", "examples": evidence, "related": "Missing"}]
        terms = [{"id": "landing", "term": "Hard landing", "examples": ["another-game"]}]
        index = atlas.build(rows, terms, None)
        result = index.describe("landing")
        self.assertEqual(result["examples"], evidence)
        self.assertEqual(result["game_ids"], ["another-game"])
        self.assertEqual(result["links"], [])
        self.assertEqual(result["plan"]["tests"], [])
        self.assertIn("Landing roll", index.omitted)

    def test_reject_cyclic_prerequisites_and_identical_variants(self):
        rows = [{"term": "A"}, {"term": "B"}]
        rules = {"profiles": {}, "experiments": {}, "variants": {},
                 "links": [{"type": "requires", "source": a, "target": b, "why": "A cycle."}
                           for a, b in [("A", "B"), ("B", "A")]]}
        with tempfile.TemporaryDirectory() as td:
            path = Path(td, "atlas.json")
            path.write_text(json.dumps(rules), encoding="utf-8")
            with self.assertRaisesRegex(gamedev.DataError, "cycle"):
                atlas.build(rows, [], None, rules_path=path)
            rules.update(links=[], variants={"A": ["same", "Same"]})
            path.write_text(json.dumps(rules), encoding="utf-8")
            with self.assertRaisesRegex(gamedev.DataError, "distinct"):
                atlas.build(rows, [], None, rules_path=path)


if __name__ == "__main__":
    unittest.main()
