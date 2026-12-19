import unittest
import hashlib
import json
from unittest.mock import patch

import answer
import evaluate
import gamedev
import profiles
import systems
import vocabulary


class BlindBenchmarkTests(unittest.TestCase):
    def test_benchmark_matches_e5d15f8(self):
        rows = vocabulary.load()
        pairs = sorted([r["request"], r["term"]] for r in rows)
        encoded = json.dumps(pairs, separators=(",", ":"), ensure_ascii=False).encode("utf8")
        self.assertEqual(hashlib.sha256(encoded).hexdigest(),
                         "888b757cfeae39d5fdc70b200976d89b24acefaa020132e768214cfda4abd8e5",
                         "Review benchmark changes before updating the reference digest")
        self.assertEqual(len(evaluate.scenarios(rows)), 10919)
        evaluate.verify_benchmark(list(reversed(rows)))
        for changed in (rows[:-1], [dict(rows[0], request="Changed"), *rows[1:]],
                        [dict(rows[0], term="Changed"), *rows[1:]]):
            with self.assertRaises(ValueError):
                evaluate.verify_benchmark(changed)

    def test_blind_index_only_exposes_independent_fields(self):
        rows = [
            dict(term="Flood", topic="Weather", request="secretrequest", definition="Rising water",
                 implementation="Raise depth", check="Check drainage",
                 note=dict(aliases=["Deluge"], phrases=["secretphrase"]),
                 examples=[dict(game="Secretgame", observation="Secretgame has rainfall")]),
            dict(term="Frost", topic="Weather", request="secretfallback"),
        ]
        glossary = vocabulary.GlossaryIndex(rows, [])
        glossary.records[0].update(request="secretrequest", future_field={"query": "secretfuture"})
        index = evaluate.blind_index(glossary)
        self.assertEqual(index.terms[0], dict(
            id="Flood", term="Flood", aliases=["Deluge"], definition="Rising water",
            topic="Weather", implementation="Raise depth", tradeoff="Check drainage",
            evidence_words=gamedev._stems("rainfall"), phrases=[], examples=[], row={}))
        self.assertEqual(index.terms[1]["definition"], "")
        self.assertFalse(index._titles)
        self.assertFalse(index._linked)
        for query in ("secretrequest", "secretphrase", "secretfuture", "secretfallback", "Secretgame"):
            with self.subTest(query=query):
                self.assertEqual(index.search(query), [])
        self.assertEqual(glossary.search("secretrequest", limit=1)["results"][0]["term"], "Flood")

    def test_blind_rankings_are_independent_of_query_order(self):
        glossary = vocabulary.GlossaryIndex([
            dict(term=name, topic="Weather", request=hidden, definition=description)
            for name, hidden, description in (("Flood", "freeze water", "rising water"),
                                              ("Frost", "rising water", "freeze water"))
        ], [])
        queries = ["freeze water", "rising water", "water"]

        def rankings(order):
            index = evaluate.blind_index(glossary)
            return {q: [(score, r["term"]) for score, r in index.search(q)] for q in order}

        forward = rankings(queries)
        self.assertEqual(forward["freeze water"][0][1], "Frost")
        self.assertEqual(forward["rising water"][0][1], "Flood")
        self.assertEqual(forward, rankings(reversed(queries)))

    def test_require_blind_90_uses_unrounded_top_one_and_implies_strict(self):
        sample = dict(total=dict(requests=10000, replay=10000, blind_top5=10000),
                      designs=dict(failures=[]), integrated=dict(failures=[]))
        with patch.object(evaluate, "_report", return_value=sample), patch("builtins.print") as output:
            for hits, expected in ((8999, 1), (9000, 1), (9001, 0)):
                sample["total"]["blind_first"] = hits
                self.assertEqual(evaluate.main(["--require-blind-90"]), expected)
                self.assertEqual(json.loads(output.call_args.args[0])["strict_failures"], 0)
            sample["total"]["replay"] -= 1
            self.assertEqual(evaluate.main(["--require-blind-90"]), 1)

    def test_require_blind_90_rejects_limit_before_evaluation(self):
        with patch.object(evaluate, "_report") as report, patch("sys.stderr"), self.assertRaises(SystemExit) as error:
            evaluate.main(["--require-blind-90", "--limit", "10919"])
        self.assertEqual(error.exception.code, 2)
        report.assert_not_called()


class EvaluationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        terms, games = gamedev.load(gamedev.DATA_DIR)
        cls.catalog = terms, games, gamedev.load_graph(gamedev.DATA_DIR, terms)
        cls.glossary = vocabulary.GlossaryIndex(vocabulary.load(), terms)
        cls.designer = systems.SystemDesigner(cls.glossary.rows, terms, cls.catalog[2], games)

    def query(self, query, engine=None, profiles=()):
        return answer.answer(query, engine, catalog=self.catalog, glossary=self.glossary,
                             profile_rows=profiles)

    def test_signals_and_contracts(self):
        tests = json.loads((evaluate.ROOT / "research/design-queries.json").read_text(encoding="utf8"))
        result = evaluate.contracts(self.designer, tests)
        self.assertGreaterEqual(result["count"], 20)
        self.assertEqual(result["failures"], [])

    def test_integrated_cases_are_independent_and_pass(self):
        indexed = {gamedev._joined(p) for t in self.catalog[0] for p in t["phrases"] + t["aliases"]}
        indexed.update(gamedev._joined(s["query"]) for s in evaluate.scenarios(self.glossary.rows))
        indexed.update(gamedev._joined(p) for r in self.glossary.rows
                       for p in r.get("note", {}).get("phrases", []))
        designs = json.loads((evaluate.ROOT / "research/design-queries.json").read_text(encoding="utf8"))
        indexed.update(gamedev._joined(s["query"]) for s in designs)
        cases = evaluate.ROUTING_CASES
        self.assertFalse(indexed.intersection(gamedev._joined(c["query"]) for c in cases))
        self.assertGreaterEqual(len(cases), 18)
        result = evaluate.integrated(self.catalog, self.glossary, profiles.load())
        self.assertEqual(result["failures"], [])
        self.assertEqual(result["passed"], len(cases))
        self.assertEqual((result["wrong_confident"], result["incomplete"]), (0, 0))
        for invalid in ([], [cases[0], cases[0]]):
            with self.assertRaises(ValueError):
                evaluate.integrated(self.catalog, self.glossary, [], invalid)

    def test_wrong_commitments_are_separate_from_incomplete_matches(self):
        target = "coyote-time"
        good = self.query(target)
        wrong = self.query("double jump")
        uncertain = self.query("double jump or coyote time")
        cases = [dict(query=q, mechanic=target, status="proposal")
                 for q in ("wrong lookup", "weak lookup", "wrong answer", "unanswered")]
        index = gamedev.LookupIndex(*self.catalog[:2])
        confident = index.resolve(target)
        found = [index.resolve("double jump"), dict(confident, score=1), confident, confident]
        with patch.object(gamedev.LookupIndex, "resolve", side_effect=found), \
                patch.object(answer, "answer", side_effect=[good, good, wrong, uncertain]):
            result = evaluate.integrated(self.catalog, self.glossary, [], cases)
        self.assertEqual((result["passed"], result["wrong_confident"], result["incomplete"]), (0, 2, 2))
        self.assertEqual([f["kind"] for f in result["failures"]],
                         ["wrong_confident", "incomplete", "wrong_confident", "incomplete"])

    def test_explicit_choices_and_exclusions_survive_compound_routing(self):
        base = "Guards track scent and rain washes it away"
        result = self.query(base + " without coyote time")
        self.assertEqual(result["status"], "clarify")
        self.assertIn("coyote-time", result["brief"]["excluded"])
        result = self.query(base + ". Jump buffering or coyote time?")
        self.assertEqual({c["id"] for c in result["choices"]}, {"jump-buffering", "coyote-time"})
        self.assertFalse(self.query("dont queue a jump before landing", "bevy").get("implementations"))

    def test_extra_route_results_fail_the_contract(self):
        index = gamedev.LookupIndex(*self.catalog[:2])
        for field, output in (("choices", "choices"), ("games", "game_choices"), ("code", "implementations")):
            case = next(c for c in evaluate.ROUTING_CASES if field in c)
            result = self.query(case["query"], "bevy", profiles.load())
            result[output].append("Other game" if field == "games" else {"id": "unrelated"})
            failure = evaluate._check_route(case, index.resolve(case["query"]), result, self.glossary)
            self.assertIn("unexpected " + field, failure["problems"])

    def test_evaluation_rejects_unscoped_or_incomplete_evidence(self):
        case = next(c for c in evaluate.ROUTING_CASES if "evidence" in c)
        response = self.query(case["query"], profiles=profiles.load())
        row = next(r for r in response["glossary"] if r["term"] == case["evidence"])
        unscoped = next(r for r in self.glossary.rows if r["term"] == row["term"])
        for change, kind in ((dict(examples=unscoped["examples"][:6]), "wrong_confident"),
                             (dict(examples=[]), "incomplete"), (dict(next_offset=6), "incomplete")):
            with self.subTest(kind=kind), patch.object(
                    answer, "answer", return_value=dict(response, glossary=[dict(row, **change)])):
                result = evaluate.integrated(self.catalog, self.glossary, [], [case])
                self.assertEqual(result[kind], 1)

    def test_strict_counts_routing_failures_but_not_blind_misses(self):
        sample = dict(total=dict(requests=1, replay=1, blind_first=0, blind_top5=0),
                      designs=dict(failures=[]), integrated=dict(failures=[]))
        failures = [{"kind": "incomplete"}, {"kind": "wrong_confident"}]
        with patch.object(evaluate, "_report", return_value=sample), patch("builtins.print") as output:
            for errors, expected in (([], 0), (failures, 2)):
                sample["integrated"]["failures"] = errors
                self.assertEqual(evaluate.main(["--strict"]), int(expected > 0))
                self.assertEqual(json.loads(output.call_args.args[0])["strict_failures"], expected)
            sample["total"]["replay"] = 0
            sample["designs"]["failures"] = [{}]
            self.assertEqual(evaluate.main([]), 0)
            self.assertEqual(json.loads(output.call_args.args[0])["strict_failures"], 4)

    def test_no_held_out_phrases_or_game_hits(self):
        index = evaluate.blind_index(self.glossary)
        self.assertFalse(any(r["phrases"] or r["examples"] for r in index.terms))
        self.assertTrue(all("request" not in r["row"] and "note" not in r["row"] for r in index.terms))
        self.assertTrue(all(not r["row"] for r in index.terms))
        entry = {"examples": [{"game": "Tiny-Town", "observation": "In TINY TOWN the river floods."}]}
        self.assertEqual(vocabulary._evidence_words(entry), gamedev._stems("river floods"))
        cases = evaluate.scenarios(self.glossary.rows)
        self.assertGreaterEqual(len(cases), 10_000)
        self.assertEqual(len(cases), len({gamedev._joined(c["query"]) for c in cases}))

    def test_survival_request_and_protected_object(self):
        result = self.query("Guards can track my scent. Rain washes it away, but I can lure them away with food.", "bevy")
        self.assertIsNone(result["brief"])
        self.assertIn("rain-washout", [r["id"] for r in result["implementations"]])
        self.assertIn("scent-trail", [r["id"] for r in result["implementations"]])
        protected = self.query("Rain should not wash away my scent and enemies should track me by scent.", "bevy")
        self.assertIn("scent", {m["id"] for m in protected["architecture"]["mechanisms"]})
        self.assertNotIn("rain-washout", [r["id"] for r in protected["implementations"]])
        unspecified = self.query("Guards track scent in rain", "bevy")
        self.assertEqual(unspecified["status"], "clarify")
        self.assertNotIn("rain-washout", [r["id"] for r in unspecified["implementations"]])
        self.assertFalse(any(e["source"] == "weather" and e["target"] == "scent"
                             for e in unspecified["architecture"]["interactions"]))

    def test_grounding_precedes_grace_in_both_orders(self):
        for text in ("Ground detection and Coyote time", "Coyote time and Ground detection"):
            design = self.designer.design(text)
            phases = {m: i for i, phase in enumerate(design["phases"]) for m in phase["mechanisms"]}
            keys = {m["term"]: m["id"] for m in design["mechanisms"]}
            self.assertLess(phases[keys["Ground detection"]], phases[keys["Coyote time"]])

    def test_cadence_comes_from_attacks(self):
        result = self.designer.design("Change the music with the rhythm of my attacks.")
        self.assertTrue(any(e["event"].startswith("CadenceChanged(") and e["target"] == "music"
                            for e in result["interactions"]))

    def test_profile_alias_and_lighting_intent(self):
        profile = {"game": "Sekiro: Shadows Die Twice", "appid": 814380, "aliases": ["Sekiro"]}
        for query in ("Sekiro 2", "I do not want Sekiro", "What makes Sekiro III hard?",
                      "How does Sekiro: 2 play?", "What makes Sekiro-2 hard?", "How does Sekiro Remastered play?", "What makes Sekiro I different?"):
            self.assertNotIn("profile", self.query(query, profiles=[profile]))
        response = self.query("What makes the combat in Sekiro feel so responsive?", "bevy",
                              profiles=[profile])
        self.assertEqual(response["profile"], profile)
        self.assertEqual(response["status"], "profile")
        self.assertNotIn("Responsive layout", [r["term"] for r in response["glossary"]])
        self.assertIsNone(response["brief"])
        self.assertFalse(response.get("engine_guidance"))
        self.assertFalse(response.get("implementations"))
        result = self.query("God rays through trees in mist at 60 FPS")
        self.assertIn("intent", result)
        profile["aliases"].append("Sekiro Shadows Die Twice")
        self.assertEqual(self.query("Sekiro Shadows Die Twice", profiles=[profile])["profile"],profile)
        self.assertIn("budget", {m["id"] for m in result["architecture"]["mechanisms"]})

    def test_profile_questions_do_not_generate_design_work(self):
        rows = profiles.load()
        for query, appid in (("How does Sekiro: Shadows Die Twice play?", 814380),
                             ("How does Subnautica Below Zero play?", 848450),
                             ("What is RimWorld?", 294100),
                             ("How does rain wash away scent in RimWorld?", 294100)):
            with self.subTest(query=query):
                response = self.query(query, "bevy", profiles=rows)
                self.assertEqual(response["profile"]["appid"], appid)
                self.assertEqual(response["status"], "profile")
                self.assertIsNone(response["brief"])
                self.assertEqual(response["reviewed"], [])
                self.assertEqual(response["choices"], [])
                for key in ("architecture", "intent", "engine_guidance", "implementations"):
                    self.assertNotIn(key, response)
                self.assertNotIn("Repeated card resolution", answer.markdown(response))
        self.assertNotIn("profile", self.query("Explain Hollow Knight Silksong", profiles=rows))

    def test_design_requests_with_reference_games_preserve_design_work(self):
        rows = profiles.load()
        for query, game, key in (
            ("How do I design a scent trail like in RimWorld? Rain washes it away.", "RimWorld", "architecture"),
            ("How do I implement coyote time and jump buffering like Hollow Knight?", "Hollow Knight", "brief"),
        ):
            with self.subTest(query=query):
                design = self.query(query, "bevy")
                response = self.query(query, "bevy", profiles=rows)
                self.assertEqual(response["profile"]["game"], game)
                self.assertTrue(response[key])
                self.assertTrue(response["implementations"])
                for field in ("status", key, "reviewed", "implementations"):
                    self.assertEqual(response[field], design[field])

    def test_two_game_question_clarifies_without_a_design(self):
        response = self.query("How does rain wash away scent in RimWorld and Valheim?", "bevy",
                              profiles=profiles.load())
        self.assertEqual(response["status"], "clarify")
        self.assertCountEqual(response["game_choices"], ["RimWorld", "Valheim"])
        self.assertIn("Which game", answer.markdown(response))
        self.assertIsNone(response["brief"])
        self.assertEqual(response["reviewed"], [])
        for key in ("profile", "architecture", "intent", "implementations", "engine_guidance"):
            self.assertNotIn(key, response)

    def test_profile_filters_evidence_before_pagination(self):
        query = "Explain mouse-only controls in RimWorld"
        original = next(r for r in self.glossary.rows if r["term"] == "Mouse-only controls")
        examples = original["examples"]
        expected = [e for e in examples if e["game"] == "RimWorld"]
        self.assertTrue(expected)
        self.assertNotIn(expected[0], examples[:6])
        response = self.query(query, "bevy", profiles=profiles.load())
        row = next(r for r in response["glossary"] if r["term"] == original["term"])
        self.assertEqual(row["examples"], expected)
        self.assertEqual(row["example_count"], len(expected))
        self.assertEqual(row["example_offset"], 0)
        self.assertIsNone(row["next_offset"])
        self.assertIn(expected[0]["observation"], answer.markdown(response))
        self.assertEqual(self.glossary.search(original["term"])["results"][0]["examples"], examples[:6])
