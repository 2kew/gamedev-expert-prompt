"""A game can support different observations for separate mechanics."""
import json
from datetime import date
import unittest

import answer
import compose
import gamedev
import semantic
import research
from test_gamedev import days_ago
from test_graph import GraphCase
from test_vocabulary import write_vocabulary


class ScopedExamples(GraphCase):
    def setUp(self):
        super().setUp()
        self.games["celeste"].update(aliases=["Mountain game"], kind="behavior", locator="Overview")
        self.note = dict(observation="Jumping still works just past the edge.",
                         url="https://example.com/jumps", locator="Late presses",
                         kind="implementation", reviewed=days_ago(300))
        self.movement[0]["observations"] = {"celeste": self.note}
        self.save()

    def test_search_plan_and_mcp_keep_game_identity_and_fallback(self):
        self.movement[0]["examples"].append("left-4-dead")
        self.save()
        terms, games = gamedev.load(self.data)
        term = next(t for t in terms if t["id"] == "coyote-time")
        expected = [{"id": "celeste", **self.games["celeste"], **self.note},
                    {"id": "left-4-dead", **self.games["left-4-dead"]}]
        code, out, err = self.run_cli("plan", "ledge forgiveness", "--json")
        self.assertEqual((code, err), (0, ""))
        for row in (self.find("coyote time")[0], json.loads(out)["results"][0], semantic.compact(term, games)):
            self.assertEqual(row["examples"], expected)
            self.assertNotIn("observations", row)
        self.assertEqual(self.find("jump buffering")[0]["examples"][0],
                         {"id": "celeste", **self.games["celeste"]})
        self.assertEqual(self.graph_json("Mountain game")["game"], {"id": "celeste", **self.games["celeste"]})
        self.assertEqual(games, self.games)
        self.assertEqual(term["observations"], {"celeste": self.note})

    def test_graph_and_answer_use_the_neighbours_observation(self):
        terms, games = gamedev.load(self.data)
        folder = write_vocabulary(self.data.parent)
        query = "bullet-time"
        expected = {**games["celeste"], **self.note}
        result = answer.answer(query, catalog=(terms, games, self.graph), folder=folder)
        self.assertEqual(result["reviewed"][0]["related_example"]["game"], expected)
        self.assertEqual(self.graph_json(query)["nodes"][0]["examples"], [{"id": "celeste", **expected}])
        for output in (self.graph_text(query), answer.markdown(result), self.graph_text("coyote time")):
            self.assertIn(self.note["locator"], output)
            self.assertIn(self.note["url"], output)
            self.assertNotIn(games["celeste"]["url"], output)

    def test_composition_keeps_two_distinct_claims_from_one_document(self):
        early = dict(self.note, kind="production", locator="Early presses",
                     observation="The team extended the jump buffer.")
        self.movement[1]["observations"] = {"celeste": early}
        self.save()
        terms, games = gamedev.load(self.data)
        catalog = terms, games, self.graph
        result = compose.compose("coyote time", include=["jump-buffering"], catalog=catalog)
        examples = [c["examples"][0] for c in result["components"] if c["selected"]]
        self.assertEqual(examples, [{**games["celeste"], **note} for note in (self.note, early)])
        output = compose.markdown(result)
        for note in (self.note, early):
            self.assertIn(note["observation"], output)
            self.assertIn(note["locator"], output)
        direct = answer.answer("jump buffering", catalog=catalog, folder=write_vocabulary(self.data.parent))
        self.assertEqual(direct["reviewed"][0]["examples"][0], {"id": "celeste", **examples[1]})

    def test_observation_review_date_is_independent(self):
        code, out, err = self.run_cli("stale")
        self.assertEqual((code, err), (0, ""))
        self.assertIn("1 due", out)
        self.assertIn("observation  coyote-time/celeste", out)
        terms, games = gamedev.load(self.data)
        record = "observation:coyote-time/celeste"
        overdue = research._overdue(terms, games, self.graph, date.today())
        self.assertEqual(overdue["count"], 1)
        self.assertEqual(overdue["oldest"][0]["record"], record)
        checks = research._source_checks(terms, games, self.graph, 0, 1000)
        self.assertIn({"url": self.note["url"], "used_by": [record]}, checks)

    def test_weekly_source_rotation_wraps_and_groups_shared_urls(self):
        terms, games = gamedev.load(self.data)
        # Three free-standing citations, then a scoped URL shared by two records.
        games = {str(i): {"url": f"https://example.com/game/{i}"} for i in range(3)}
        terms = [dict(term, observations={"celeste": self.note}) for term in terms[:2]]
        weekly = research.SOURCE_CHECKS["weekly"]
        urls = [game["url"] for game in games.values()]
        urls.append(self.note["url"])
        for week in (0, 1, 2):
            batch = research._source_checks(terms[:2], games, None, week, weekly)
            self.assertEqual([item["url"] for item in batch],
                             [urls[(week * weekly + i) % len(urls)] for i in range(weekly)])
            for item in batch:
                if item["url"] == self.note["url"]:
                    self.assertEqual(len(item["used_by"]), 2)

    def test_invalid_observations(self):
        incomplete = self.note.copy()
        del incomplete["locator"]
        invalid = [None, [], {}, {"left-4-dead": self.note}, {"unknown": self.note}]
        invalid += [{"celeste": note} for note in (
            None, [], incomplete, dict(self.note, title="Different game"),
            dict(self.note, aliases=[]), dict(self.note, observation=" "), dict(self.note, locator=1),
            dict(self.note, locator="Invisible\u034f"), dict(self.note, observation="<b>Markup</b>"),
            dict(self.note, kind="maybe"), dict(self.note, kind=[]), dict(self.note, url="http://example.com"),
            dict(self.note, url="https://login@example.com/"), dict(self.note, url="https://example.com/?token=x"),
            dict(self.note, url="https://127.0.0.1/source"), dict(self.note, url="https://example.local/source"),
            dict(self.note, url="https:///missing-host"), dict(self.note, reviewed="2025-02-29"),
            dict(self.note, reviewed=days_ago(-5)))]
        for value in invalid:
            with self.subTest(value=value):
                self.movement[0]["observations"] = value
                self.save()
                with self.assertRaisesRegex(gamedev.DataError, "coyote-time.*observations"):
                    gamedev.load(self.data)

    def test_unknown_referenced_game_and_invalid_optional_game_fields(self):
        self.movement[0]["examples"].append("unknown")
        self.movement[0]["observations"]["unknown"] = self.note
        self.games["celeste"].update(kind="theory", locator="")
        self.save()
        with self.assertRaises(gamedev.DataError) as raised:
            gamedev.load(self.data)
        for detail in ("example game 'unknown'", "'kind'", "'locator'"):
            self.assertIn(detail, str(raised.exception))


if __name__ == "__main__":
    unittest.main()
