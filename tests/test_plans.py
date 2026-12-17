"""Tests for optional term plans. Fixtures only: no published record is assumed."""

import json
import unittest

from test_gamedev import DataCase, make_term


def make_plan(**changes):
    return {
        "question": "Should grabbing be automatic or need a button?",
        "options": ["Automatic near an edge", "Only while a button is held"],
        "steps": ["Detect a reachable edge.", "Snap the hands to it.", "Play the climb."],
        "cases": [
            {"when": "falling past an edge", "then": "grab and stop falling"},
            {"when": "standing on the ground", "then": "do nothing"},
        ],
        "interrupts": ["Taking damage drops the player."],
        "tests": ["Fall past an edge and grab it.", "Walk past an edge without grabbing."],
        **changes,
    }


def without(field):
    plan = make_plan()
    del plan[field]
    return plan


class PlanCase(DataCase):
    def setUp(self):
        super().setUp()
        self.ledge = make_term(
            "ledge-grab",
            "Ledge grab",
            ["catch the edge of a platform and climb up"],
            "Catches a nearby edge so the player can climb onto it.",
            aliases=["mantle"],
            related=["coyote-time", "hitstop"],
            examples=["celeste"],
            plan=make_plan(),
        )
        self.movement.append(self.ledge)
        self.save()

    def plan_json(self, query):
        code, out, err = self.run_cli("plan", query, "--json")
        self.assertEqual((code, err), (0, ""))
        return json.loads(out)


class PlanCommandTests(PlanCase):
    def test_json_has_the_full_record_and_component_summaries(self):
        query = "catch a platform edge and climb"
        output = self.plan_json(query)
        self.assertEqual(set(output), {"query", "results", "suggestions"})
        self.assertEqual(output["query"], query)
        (result,) = output["results"]
        components = result.pop("components")
        self.assertEqual([result], self.find(query, "--limit", "1"))
        self.assertEqual(result["plan"], make_plan())
        self.assertEqual(result["related"], ["coyote-time", "hitstop"])
        self.assertEqual(
            components,
            [
                {field: term[field] for field in ("id", "term", "definition")}
                for term in (self.movement[0], self.combat[0])
            ],
        )

    def test_text_shows_every_part_in_order(self):
        code, out, err = self.run_cli("plan", "catch a platform edge and climb")
        self.assertEqual((code, err), (0, ""))
        position = 0
        for expected in (
            "Ledge grab [ledge-grab]",
            "Definition: Catches a nearby edge",
            "Decide first: Should grabbing be automatic",
            "- Only while a button is held",
            "1. Detect a reachable edge.",
            "3. Play the climb.",
            "When: falling past an edge",
            "Then: grab and stop falling",
            "- Taking damage drops the player.",
            "- Walk past an edge without grabbing.",
            "Coyote time [coyote-time]",
            "Hitstop [hitstop]",
        ):
            self.assertIn(expected, out[position:])
            position = out.index(expected, position)

    def test_best_of_several_plans_is_returned(self):
        self.combat[0]["plan"] = make_plan(question="How long is the pause?")
        self.save()
        for query, expected in {
            "freeze briefly when a hit connects": "hitstop",
            "climb up a platform edge": "ledge-grab",
            "ledge-grab": "ledge-grab",
            "Mantle": "ledge-grab",
        }.items():
            with self.subTest(query):
                self.assertEqual([r["id"] for r in self.plan_json(query)["results"]], [expected])

    def test_planned_term_wins_over_a_slightly_better_term_without_one(self):
        twin = make_term(
            "edge-hang",
            "Edge hang",
            ["catch the edge of a platform and climb"],
            "Holds the player on a nearby ledge.",
        )
        self.movement.append(twin)
        self.save()
        query = "catch the edge of a platform and climb"
        self.assertEqual(self.ids(query), ["edge-hang", "ledge-grab"])
        output = self.plan_json(query)
        self.assertEqual(output["results"][0]["id"], "ledge-grab")
        self.assertEqual([s["id"] for s in output["suggestions"]], ["edge-hang"])
        self.assertIn("Also consider: Edge hang", self.run_cli("plan", query)[1])

    def test_plan_well_below_the_best_term_is_only_a_suggestion(self):
        self.ledge["phrases"] = ["press jump before landing on a narrow platform ledge"]
        self.save()
        query = "press jump right before landing"
        self.assertEqual(self.ids(query)[0], "jump-buffering")
        self.assertIn("ledge-grab", self.ids(query))
        output = self.plan_json(query)
        self.assertEqual(output["results"], [])
        planned = {s["id"]: s["has_plan"] for s in output["suggestions"]}
        self.assertEqual((planned["jump-buffering"], planned["ledge-grab"]), (False, True))
        out = self.run_cli("plan", query)[1]
        self.assertIn("[jump-buffering] (no plan)", out)
        self.assertIn("[ledge-grab] (has its own plan)", out)

    def test_no_components(self):
        self.ledge["related"] = []
        self.save()
        self.assertEqual(self.plan_json("ledge grab")["results"][0]["components"], [])
        self.assertNotIn("Components", self.run_cli("plan", "ledge grab")[1])

    def test_unplanned_match_falls_back_to_terms(self):
        output = self.plan_json("press jump right before landing")
        self.assertEqual(output["results"], [])
        first = output["suggestions"][0]
        self.assertEqual(set(first), {"id", "term", "definition", "has_plan"})
        self.assertEqual(first["id"], "jump-buffering")

        code, out, err = self.run_cli("plan", "press jump right before landing")
        self.assertEqual((code, err), (0, ""))
        self.assertIn("No matching plan.", out)
        self.assertIn("Jump buffering [jump-buffering] (no plan)", out)

    def test_naming_an_unplanned_term_never_returns_a_neighbours_plan(self):
        self.ledge["phrases"] = ["ledge forgiveness"]
        self.save()
        for query in ("coyote time", "ledge forgiveness"):
            with self.subTest(query):
                output = self.plan_json(query)
                self.assertEqual(output["results"], [])
                self.assertEqual(output["suggestions"][0]["id"], "coyote-time")

    def test_nothing_matches(self):
        output = self.plan_json("chocolate cake recipe")
        self.assertEqual((output["results"], output["suggestions"]), ([], []))
        code, out, _ = self.run_cli("plan", "chocolate cake recipe")
        self.assertEqual(code, 0)
        self.assertIn("No matching plan.", out)
        self.assertIn("Try describing", out)

    def test_vocabulary_without_any_plans(self):
        del self.ledge["plan"]
        self.save()
        output = self.plan_json("ledge grab")
        self.assertEqual(output["results"], [])
        self.assertEqual(output["suggestions"][0]["id"], "ledge-grab")

    def test_bad_usage_exits_2(self):
        for args in (["plan"], ["plan", " ?! "]):
            with self.subTest(args):
                self.assertEqual(self.run_cli(*args)[0], 2)


class SearchWithPlansTests(PlanCase):
    def test_hint_only_on_planned_terms_and_it_works(self):
        _, out, _ = self.run_cli("search", "celeste")
        self.assertEqual(out.count("[coyote-time]"), 1)
        self.assertEqual(out.count("Plan available"), 1)
        self.assertIn("python gamedev.py plan ledge-grab\n", out)
        self.assertEqual(self.plan_json("ledge-grab")["results"][0]["id"], "ledge-grab")

    def test_json_includes_plan_only_where_present(self):
        results = {result["id"]: result for result in self.find("celeste")}
        self.assertEqual(results["ledge-grab"]["plan"], make_plan())
        self.assertNotIn("plan", results["coyote-time"])
        self.assertNotIn("components", results["ledge-grab"])


class PlanCheckTests(PlanCase):
    def problems(self, plan):
        self.ledge["plan"] = plan
        self.save()
        code, out, err = self.run_cli("check")
        if code:
            self.assertEqual(out, "")
        return err.splitlines()

    def test_valid_plan(self):
        self.assertEqual(self.problems(make_plan()), [])

    def test_each_problem_is_reported_once_with_its_location(self):
        case = {"when": "falling", "then": "grab"}
        tests = [
            (None, "must be a JSON object"),
            ([], "must be a JSON object"),
            (make_plan(question=" "), "'question' must be a non-empty string"),
            (make_plan(options=["only one"]), "'options' needs at least 2 entries"),
            (make_plan(options="a, b"), "'options' must be an array of non-empty strings"),
            (make_plan(options=["Same", "same"]), "'options' repeats 'same'"),
            (make_plan(steps=[]), "'steps' needs at least one entry"),
            (make_plan(steps=["ok", 3]), "'steps' must be an array of non-empty strings"),
            (make_plan(interrupts=[]), "'interrupts' needs at least one entry"),
            (make_plan(tests=["only one"]), "'tests' needs at least 2 entries"),
            (make_plan(cases={}), "'cases' must be an array of objects"),
            (make_plan(cases=[case]), "'cases' needs at least 2 entries"),
            (make_plan(cases=[case, "x"]), "case 2: must be a JSON object"),
            (make_plan(cases=[case, {"when": "x"}]), "case 2: missing 'then'"),
            (
                make_plan(cases=[{"when": "", "then": "x"}, case]),
                "case 1: 'when' must be a non-empty string",
            ),
        ]
        tests += [(without(field), f"missing '{field}'") for field in make_plan()]
        where = "error: terms/movement.json: entry 3 (ledge-grab): plan: "
        for plan, expected in tests:
            with self.subTest(expected):
                self.assertEqual(self.problems(plan), [where + expected])

    def test_invalid_plan_stops_every_lookup(self):
        self.problems({})
        for command in ("search", "plan"):
            with self.subTest(command):
                code, out, err = self.run_cli(command, "ledge grab", "--json")
                self.assertEqual((code, out), (1, ""))
                self.assertIn("plan: missing 'question'", err)


if __name__ == "__main__":
    unittest.main()
