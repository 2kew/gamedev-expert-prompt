"""Release checks on the published catalogs, independent of the authoring pipeline."""

from collections import defaultdict
import unittest

import evaluate
import gamedev
import kit
import profiles
import quality
import vocabulary
from kit.rules import catalog


class PublishedCoverage(unittest.TestCase):
    def test_complete_glossary_and_evidence(self):
        rows = vocabulary.load()
        self.assertGreaterEqual(len(rows), 10_000)
        self.assertGreaterEqual(len(evaluate.scenarios(rows)), 10_000)
        self.assertEqual(set(rows.cues), {row["term"] for row in rows})
        self.assertEqual(len(set(rows.cues.values())), len(rows))
        fields = ("request", "definition", "implementation", "check", "related", "examples")
        incomplete = [row["term"] for row in rows if not all(row.get(key) for key in fields)]
        self.assertEqual(incomplete, [])
        # Multiple URLs supporting one title count once for depth. Never add
        # copies of glossary evidence appearing in profiles or graph nodes.
        games = [{gamedev._joined(item["game"]) for item in row["examples"]} for row in rows]
        self.assertGreaterEqual(sum(map(len, games)), 100_000)
        self.assertGreaterEqual(sum(len(group) >= 2 for group in games), 5_000)

    def test_connected_mechanics_and_worked_plans(self):
        terms, games = gamedev.load(gamedev.DATA_DIR)
        nodes = gamedev.load_graph(gamedev.DATA_DIR, terms)["nodes"]
        self.assertEqual(set(nodes), {term["id"] for term in terms})
        self.assertGreaterEqual(len(nodes), 5_000)
        self.assertFalse([term["id"] for term in terms if not term["examples"]
                          or not set(term["examples"]).issubset(games)])
        # Check weak connectivity, keeping the direction of prerequisites intact.
        neighbors = defaultdict(set)
        for key, node in nodes.items():
            self.assertTrue(node["tests"] and node["techniques"] and node["links"], key)
            for link in node["links"]:
                neighbors[key].add(link["target"])
                neighbors[link["target"]].add(key)
        seen = set()
        pending = [next(iter(nodes))]
        while pending:
            current = pending.pop()
            if current not in seen:
                seen.add(current)
                pending.extend(neighbors[current] - seen)
        self.assertEqual(seen, set(nodes))

        worked = set()
        for term in terms:
            plan = term.get("plan")
            if plan:
                self.assertFalse(quality.plan_issues(plan), term["id"])
                self.assertGreaterEqual(len(plan["steps"]), 3, term["id"])
                worked.add(tuple(map(gamedev._fold, plan["steps"])))
        self.assertGreaterEqual(len(worked), 2_500)

    def test_profiles_and_portable_rules(self):
        games = profiles.load()
        self.assertGreaterEqual(len({game["appid"] for game in games}), 500)
        for game in games:
            self.assertGreaterEqual(len({f["area"] for f in game["facts"]}), 4, game["game"])
            self.assertGreaterEqual(len({f["observation"] for f in game["facts"]}), 10, game["game"])
            self.assertGreaterEqual(len(game["analysis"]), 3, game["game"])
        self.assertEqual(set(kit.TARGETS), set(gamedev.ENGINES))
        self.assertGreaterEqual(len(catalog()), 1_000)
