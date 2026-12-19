"""The private queue, intake and report use disposable project roots."""
import contextlib
import io
import json
import os
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta

import gamedev
import intake
import pipeline
import proposals
import vocabulary
from test_graph import GraphCase
from test_vocabulary import NOTE, write_vocabulary


class PipelineTests(GraphCase):
    def setUp(self):
        super().setUp()
        self.root = self.data.parent.resolve()
        self.today = date.today()
        write_vocabulary(self.root)
        self.game_file = self.root / "research/games.tsv"
        self.game_file.parent.mkdir()
        self.game_file.write_text("title\tfocus\nCeleste\tMovement\n" +
                                  "".join(f"Sample {i}\tFocus {i%4}\n" for i in range(120)))
        self.before = proposals._snapshot(self.data)

    def tearDown(self):
        self.assertEqual(self.before, proposals._snapshot(self.data))

    def claim(self, size=2, now=10):
        return pipeline.queue(self.root, self.today, True, size, now=now)

    def write_glossary(self, extra=0):
        lines = ["# Glossary", vocabulary.GLOSSARY]
        for topic, names in [
            ("Motion", ["Foot IK blending", "Foot IK", "Look-at constraint",
                        *(f"Extra {i}" for i in range(extra))]),
            ("Timing", ["Input window", "Hit pause"]),
        ]:
            lines.extend(["## " + topic, vocabulary.FULL_HEADER, vocabulary.FULL_DIVIDER])
            for name in names:
                other = "Foot IK" if name == "Input window" else "Input window"
                lines.append(f"| {name} | Try {name} | Describe the observed motion. | "
                             f"Adjust the target pose. | Test on uneven stairs. | {other} |")
        folder = write_vocabulary(self.root, "\n".join(lines))
        (folder / "notes.json").write_text(json.dumps({"Foot IK": NOTE}))
        (folder / "evidence").mkdir()
        return folder / "evidence/fixture.json"

    def example(self, term, game="Sample 0", source="manual", kind="behavior"):
        return dict(term=term, game=game, url=f"https://example.com/{source}", kind=kind,
                    locator="Motion chapter", observation=f"The fixture illustrates {term}.",
                    reviewed=self.today.isoformat())

    def test_publisher_passages_are_separate_from_store_categories(self):
        path = self.write_glossary()
        prefix = "Steam snapshot 6acd6844, AppID 123, "
        path.write_text(json.dumps([
            dict(self.example("Foot IK"), locator=prefix + "Categories / Steam Cloud"),
            dict(self.example("Input window"), locator=prefix + "About the game [0,5)"),
            self.example("Hit pause"),
        ]))
        report = pipeline.queue(self.root, self.today)
        glossary = report["glossary"]
        self.assertEqual(glossary["advertised_feature_links"], 1)
        self.assertEqual(glossary["publisher_passage_links"], 1)
        self.assertEqual(glossary["other_links"], 1)
        self.assertIn("Publisher passages: 1 of the above links", pipeline.dashboard(report))

    def test_original_glossary_evidence_is_live_and_independent_of_promotions(self):
        path = self.write_glossary()
        initial = pipeline.queue(self.root, self.today)
        self.assertEqual(initial["published"]["glossary"], 4)  # Hit pause is a mechanics alias.
        self.assertEqual(initial["glossary"]["technical_notes"], 1)
        self.assertEqual(initial["glossary"]["game_evidence"]["missing"], 5)
        path.write_text(json.dumps([
            self.example("Foot IK blending"),
            self.example("Foot IK blending", "Sample 1", "talk", "implementation"),
            self.example("Input window", "Sample-0"),
            self.example("Input window", source="notes", kind="production"),
        ]))
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            self.assertEqual(pipeline.main(["status", "--json"], self.root), 0)
        report = json.loads(output.getvalue())
        self.assertEqual(report["published"], initial["published"])
        self.assertEqual(report["glossary"]["by_topic"], {"Motion": 3, "Timing": 1})
        evidence = report["glossary"]["game_evidence"]
        topics = evidence.pop("by_topic")
        self.assertEqual(evidence, dict(total=5, verified=2, missing=3,
                         missing_terms=["Foot IK", "Look-at constraint", "Hit pause"],
                         distinct_games=2, distinct_sources=3, links=4, term_game_pairs=3,
                         with_two_or_more_games=1))
        self.assertEqual(topics["Timing"], dict(total=2, verified=1, missing=1,
                         missing_terms=["Hit pause"], distinct_games=1, distinct_sources=2,
                         links=2, term_game_pairs=1, with_two_or_more_games=0))
        self.assertEqual(topics["Motion"]["missing_terms"], ["Foot IK", "Look-at constraint"])
        self.assertEqual(report["available"]["game"], 120)
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            self.assertEqual(pipeline.main(["status"], self.root), 0)
        self.assertIn("2/5 verified | 3 missing | 1 with 2+ games", output.getvalue())
        self.assertFalse((self.root / ".local").exists())
        path.write_text(json.dumps([self.example("Hit pause")]))
        after = pipeline.queue(self.root, self.today)
        self.assertEqual(after["published"], initial["published"])
        updated = after["glossary"]["game_evidence"]
        self.assertEqual(updated["verified"], 1)
        self.assertNotIn("Hit pause", updated["missing_terms"])

    def test_missing_first_with_active_checked_pending_and_private_concepts(self):
        path = self.write_glossary()
        path.write_text(json.dumps([self.example("Foot IK blending"), self.example("Input window")]))
        folder = self.root / ".local/runs"
        folder.mkdir(parents=True)
        (folder / "concepts-private.tsv").write_text("term\tfocus\nPrivate term\tAnimation\n")
        first = pipeline.queue(self.root, self.today, True, 1, now=10, only="concept")
        self.assertEqual([j["name"] for j in first["jobs"]], ["Foot IK"])
        second = pipeline.queue(self.root, self.today, True, 2, now=11, only="concept")
        self.assertEqual([j["name"] for j in second["jobs"]], ["Hit pause", "Look-at constraint"])
        pipeline.finish(self.root, first["lease"], "retry", now=12)
        pipeline.finish(self.root, second["lease"], "checked", now=12)
        (folder / "trial.json").write_text(json.dumps(self.observations()))
        intake.stage(self.root, "trial", True)
        report = pipeline.queue(self.root, self.today, now=13)
        self.assertEqual(report["glossary"]["game_evidence"]["missing_terms"],
                         ["Foot IK", "Look-at constraint", "Hit pause"])
        self.assertEqual(report["candidates"]["concepts"], 1)
        self.assertEqual(report["available"]["concept"], 3)
        last = pipeline.queue(self.root, self.today, True, 5, now=14, only="concept")
        self.assertCountEqual([j["name"] for j in last["jobs"]],
                              ["Private term", "Input window", "Foot IK blending"])

    def test_missing_glossary_leases_respect_daily_cap(self):
        self.write_glossary(extra=50)
        group = pipeline.queue(self.root, self.today, True, 45, now=10, only="concept")
        self.assertEqual(len(group["jobs"]), 45)
        self.assertIsNone(pipeline.queue(self.root, self.today, True, 1, now=11, only="concept")["lease"])
        report = pipeline.queue(self.root, self.today, now=12)
        self.assertEqual(report["available"]["concept"], 10)
        self.assertEqual(report["glossary"]["game_evidence"]["missing"], 55)

    def test_read_only_status_and_persistent_assignments(self):
        initial = pipeline.queue(self.root, self.today)
        self.assertFalse((self.root / ".local").exists())
        self.assertEqual(initial["available"]["game"], 120)
        self.assertEqual(initial["available"]["concept"], 4)
        self.assertEqual(initial["glossary"]["game_evidence"]["total"], 0)
        first = self.claim()
        second = self.claim()
        self.assertNotEqual(first["lease"], second["lease"])
        self.assertTrue(set(r["name"] for r in first["jobs"]).isdisjoint(r["name"] for r in second["jobs"]))
        pipeline.finish(self.root, first["lease"], "checked", now=12)
        self.assertRaises(ValueError, pipeline.finish, self.root, first["lease"], "checked", 20)
        pipeline.finish(self.root, second["lease"], "retry", now=15)
        self.assertEqual(second["jobs"], self.claim()["jobs"])
        status = pipeline.queue(self.root, self.today, now=40)
        self.assertEqual(status["today"]["game"]["checked"], 2)
        self.assertEqual(status["published"], initial["published"])
        self.assertIn("Coverage gaps", pipeline.dashboard(status))

    def test_expiry_and_no_duplicate_assignments(self):
        first = self.claim()
        later = 10 + pipeline.LEASE_SECONDS
        self.assertRaises(ValueError, pipeline.finish, self.root, first["lease"], "checked", later)
        again = self.claim(now=later)
        self.assertEqual(again["jobs"], first["jobs"])
        pipeline.finish(self.root, again["lease"], "no-evidence", later+1)
        tomorrow = pipeline.queue(self.root, self.today + timedelta(days=1), now=later+100)
        self.assertEqual(tomorrow["available"]["game"], 118)
        due = pipeline.queue(self.root, self.today+timedelta(days=pipeline.REVISIT_DAYS), now=later+100)
        self.assertEqual(due["available"]["game"], 120)

    def test_failed_first_write_and_malformed_rejection(self):
        self.assertRaises(ValueError, pipeline.finish, self.root, "missing", "checked")
        folder = self.root / ".local/proposals"
        folder.mkdir()
        path = folder / "broken.json"
        path.write_bytes(b"{")
        proposals._review_path(path).write_text(json.dumps(dict(
            proposal_sha256=proposals._sha256(path.read_bytes()),
            data_sha256=proposals._data_digest(self.before),
            verdict="reject", note="Unreadable", reviewed_at="2026-01-01")))
        report = pipeline.queue(self.root, self.today)
        self.assertEqual(report["proposals"]["rejected"]["files"], ["broken"])
        self.assertFalse(report["proposals"]["pending"]["files"])
        self.assertEqual(len(self.claim()["jobs"]), 4)

    def test_concurrent_requests_respect_daily_capacity(self):
        with ThreadPoolExecutor(max_workers=4) as pool:
            groups = list(pool.map(self.claim, [10]*5))
        names = [job["name"] for group in groups for job in group["jobs"] if job["kind"] == "game"]
        self.assertEqual(len(names), len(set(names)))
        self.assertEqual(len(names), pipeline.DAILY["game"])
        self.assertIsNone(self.claim()["lease"])

    def test_refuses_linked_state(self):
        self.claim()
        path = self.root / ".local/runs/work.sqlite3"
        os.link(path, self.root / "other")
        with self.assertRaises(ValueError):
            self.claim()

    def test_table_duplicates_and_empty_rows(self):
        for raw in ["title\tfocus\nA B\tOne\nAB\tTwo\n", "title\tfocus\n\tOne\n", "unexpected\n"]:
            self.game_file.write_text(raw)
            with self.assertRaises(ValueError):
                self.claim()

    def observations(self):
        return dict(summary="Exercise the converter.", observations=[
            dict(id="sample-0", title="Sample 0", url="https://example.com/fixture",
                 date=self.today.isoformat(), section="Movement", observation="Player can slide.",
                 illustrates=["foot-ik", "coyote-time"])], concepts={"foot-ik": dict(
                    term="Foot IK", phrases=["put the boots on stairs"], definition="Align the feet.",
                    implementation="Adjust leg targets.", tradeoff="Check uneven surfaces.",
                    links=[["interacts", "state-machine", "Select the stance."]],
                    techniques=["grace-timer"], tests=["Stand on stairs."])})

    def test_intake_is_opt_in_and_never_publishes(self):
        folder = self.root / ".local/runs"
        folder.mkdir(parents=True)
        path = folder / "trial.json"
        path.write_text(json.dumps(self.observations()))
        dry = intake.stage(self.root, "trial", False)
        self.assertFalse((self.root / ".local/proposals").exists())
        saved = intake.stage(self.root, "trial", True)
        self.assertEqual(saved["proposal_sha256"], dry["proposal_sha256"])
        draft = self.root / ".local/proposals/trial.json"
        self.assertFalse(proposals._review_path(draft).exists())
        record = json.loads(draft.read_bytes())
        self.assertEqual(record["terms"][0]["examples"], ["sample-0"])
        self.assertEqual(record["extend"]["coyote-time"]["examples"], ["sample-0"])
        self.assertIn("Movement", record["evidence"][0]["supports"])
        report = pipeline.queue(self.root, self.today)
        self.assertEqual(report["available"], {"game":119, "concept":3})
        self.assertEqual(report["proposals"]["pending"]["terms"], 1)
        self.assertRaises(ValueError, intake.stage, self.root, "trial", True)
        self.assertRaises(ValueError, intake.stage, self.root, "../escape", True)
        (folder / "copy.json").write_bytes(path.read_bytes())
        self.assertRaises(ValueError, intake.stage, self.root, "copy", True)

    def test_no_guessed_terms_or_invalid_sources(self):
        for field, bad in (("illustrates", []), ("illustrates", ["typo"]),
                           ("url", "http://example.com"), ("observation", ""), ("date", "yesterday")):
            sample = self.observations()
            sample["observations"][0][field] = bad
            with self.subTest(field), self.assertRaises((ValueError, gamedev.DataError)):
                intake.compile_draft(sample, self.before)
        sample = self.observations()
        sample["observations"][0]["illustrates"] = ["coyote-time"]
        self.assertRaises(ValueError, intake.compile_draft, sample, self.before)

    def test_private_refill_and_single_item(self):
        folder = self.root / ".local/runs"
        folder.mkdir(parents=True)
        for label in ("a", "b"):
            (folder / f"games-{label}.tsv").write_text("title\tfocus\nPrivate lead\tTools\n")
            (folder / f"concepts-{label}.tsv").write_text("term\tfocus\nPrivate term\tTools\n")
        self.assertEqual(pipeline.queue(self.root, self.today)["available"], {"game":121, "concept":5})
        job = pipeline.queue(self.root, self.today, True, 1, only="concept")
        self.assertEqual([j["kind"] for j in job["jobs"]], ["concept"])

    def test_pending_alias_and_corrected_rejection(self):
        folder = self.root / ".local/runs"
        folder.mkdir(parents=True)
        original = self.observations()
        original["observations"][0]["aliases"] = ["Sample 1"]
        for name in ("original", "copy"):
            (folder / f"{name}.json").write_text(json.dumps(original))
        saved = intake.stage(self.root, "original", True)
        self.assertEqual(pipeline.queue(self.root, self.today)["available"]["game"], 118)
        revision = dict(summary="Corrected.", concepts={}, observations=[dict(
            original["observations"][0], id="different", title="Sample 1", aliases=[],
            illustrates=["coyote-time"])])
        (folder / "revision.json").write_text(json.dumps(revision))
        with self.assertRaisesRegex(ValueError, "overlapping"):
            intake.stage(self.root, "revision", True)
        path = self.root / ".local/proposals/original.json"
        proposals._review_path(path).write_text(json.dumps(dict(
            proposal_sha256=saved["proposal_sha256"], data_sha256=saved["data_sha256"],
            verdict="reject", note="Wrong name", reviewed_at="2026-01-01")))
        self.assertRaises(gamedev.DataError, intake.stage, self.root, "copy", True)
        self.assertTrue(intake.stage(self.root, "revision", True)["staged"])
        os.link(folder / "copy.json", folder / "linked.json")
        self.assertRaises(ValueError, intake.stage, self.root, "linked", False)
