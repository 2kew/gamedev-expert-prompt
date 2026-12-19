"""Tests for proposals.py. Every test works on a temporary copy, never on data/."""

import contextlib
import copy
import hashlib
import io
import json
import os
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import gamedev
import proposals
from test_gamedev import days_ago, make_game, make_term
from test_graph import GraphCase, link, node

URL = "https://example.com/talk"


def make_proposal():
    return {
        "summary": "Add the wall slide and one game that shows it.",
        "games": {"hollow-knight": make_game("Hollow Knight", url=URL)},
        "terms": [
            make_term("wall-slide", "Wall slide", ["slip down the side slowly while holding on"],
                      "Holding toward a surface slows the fall.", examples=["hollow-knight"]),
        ],
        "nodes": {"wall-slide": node(link("requires", "state-machine"), techniques=["grace-timer"])},
        "evidence": [{"url": URL, "supports": "Shows the wall slide in play."}],
        "extend": {"hitstop": {"phrases": ["tiny stutter whenever the sword strikes"],
                               "aliases": ["impact freeze"], "examples": ["hollow-knight"]}},
    }


class ProposalCase(GraphCase):
    def setUp(self):
        super().setUp()
        self.proposal = make_proposal()
        self.proposal["evidence"].append({"url": URL, "supports": "Uses hitstop on each strike."})
        self.file = self.data.parent / "idea.json"
        self.sidecar = self.data.parent / "idea.json.review.json"
        self.put()
        self.original = self.tree()

    def put(self, text=None):
        self.file.write_text(text or json.dumps(self.proposal), encoding="utf-8")

    def tree(self):
        return {path.relative_to(self.data).as_posix(): path.read_bytes()
                for path in self.data.rglob("*") if path.is_file()}

    def digest(self):
        return hashlib.sha256(self.file.read_bytes()).hexdigest()

    def cli(self, *args):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            try:
                code = proposals.main([str(arg) for arg in args], self.data)
            except SystemExit as stop:
                code = stop.code
        return code, out.getvalue(), err.getvalue()

    def check(self):
        return self.cli("check", self.file)

    def review(self, verdict="approve", note="Opened the talk and confirmed both claims."):
        return self.cli("review", self.file, "--verdict", verdict, "--note", note)

    def apply(self, digest=None):
        return self.cli("apply", self.file, "--approve", digest or self.digest())

    def assertRefused(self, result, text):
        code, _, err = result
        self.assertEqual(code, 1, err)
        self.assertIn(text, err)
        self.assertEqual(self.tree(), self.original)

    def assertOk(self, result):
        self.assertEqual((result[0], result[2]), (0, ""))
        return result[1]


class HappyPathTests(ProposalCase):
    def test_intervening_draft_change_blocks_apply(self):
        self.assertOk(self.review())
        validate = proposals._validate
        def edit(*args):
            result = validate(*args)
            self.put("{}")
            return result
        with mock.patch.object(proposals, "_validate", side_effect=edit):
            self.assertRefused(self.apply(), "changed during validation")

    def test_hardlinked_review_refused(self):
        self.assertOk(self.review())
        os.link(self.sidecar, self.file.parent / "another-copy")
        self.assertRefused(self.apply(), "unlinked")

    def test_expected_review_pair(self):
        args = ["review", self.file, "--verdict", "approve", "--note", "Fixture source."]
        data = proposals._data_digest(proposals._snapshot(self.data))
        for proposal, catalog in (("0"*64, data), (self.digest(), "0"*64)):
            self.assertRefused(self.cli(*args, "--expect-proposal", proposal, "--expect-data", catalog),
                               "matching reviewer digests")
            self.assertFalse(self.sidecar.exists())
        self.assertOk(self.cli(*args, "--expect-proposal", self.digest(), "--expect-data", data))

    def test_dump_uses_the_majority_line_ending(self):
        for primary, odd in ((b"\n", b"\r\n"), (b"\r\n", b"\n")):
            data = proposals._dump({"key": "value"}, b"one" + primary + b"two" + primary + b"three" + odd)
            self.assertEqual(data, primary.join([b"{", b'  "key": "value"', b"}", b""]))

    def test_check_review_apply(self):
        out = self.assertOk(self.check())
        self.assertIn(self.digest(), out)
        self.assertIn("Review: none yet", out)
        self.assertFalse(self.sidecar.exists())

        self.assertOk(self.review())
        self.assertEqual(self.tree(), self.original)
        self.assertIn("approve (current)", self.assertOk(self.check()))

        self.assertOk(self.apply())
        terms, games = gamedev.load(self.data)
        graph = gamedev.load_graph(self.data, terms)
        by_id = {term["id"]: term for term in terms}
        self.assertEqual(json.loads((self.data / "terms/discoveries.json").read_text("utf-8")),
                         self.proposal["terms"])
        self.assertEqual(games["hollow-knight"], self.proposal["games"]["hollow-knight"])
        self.assertEqual(graph["nodes"]["wall-slide"], self.proposal["nodes"]["wall-slide"])
        self.assertEqual(by_id["hitstop"]["aliases"], ["hit pause", "impact freeze"])
        self.assertEqual(by_id["hitstop"]["examples"], ["left-4-dead", "hollow-knight"])
        self.assertEqual(set(self.tree()), {*self.original, "terms/discoveries.json"})
        self.assertEqual(self.tree()["terms/movement.json"], self.original["terms/movement.json"])

        self.original = self.tree()
        self.assertRefused(self.apply(), "changed after the review")
        self.assertRefused(self.check(), "already exists")

    def test_second_proposal_appends_to_the_same_topic(self):
        self.assertOk(self.review())
        self.assertOk(self.apply())
        self.proposal = {
            "summary": "Add one more term.", "games": {},
            "terms": [make_term("ledge-grab", "Ledge grab", ["catch the edge with my hands"],
                                "Hang from a corner.", examples=["celeste"])],
            "nodes": {"ledge-grab": node(link("interacts", "wall-slide"), techniques=["grace-timer"])},
            "evidence": [{"url": URL, "supports": "Demonstrates a ledge grab."}],
        }
        self.put()
        self.assertOk(self.review())
        self.assertOk(self.apply())
        added = json.loads((self.data / "terms/discoveries.json").read_text("utf-8"))
        self.assertEqual([term["id"] for term in added], ["wall-slide", "ledge-grab"])

    def test_extension_alone_keeps_line_endings_and_other_files(self):
        path = self.data / "terms/combat.json"
        path.write_bytes((json.dumps(self.combat, indent=2) + "\n").replace("\n", "\r\n").encode())
        self.original = self.tree()
        self.proposal.update(games={}, terms=[], nodes={},
                             extend={"hitstop": {"phrases": ["tiny stutter on a strike"]}})
        self.put()
        self.assertOk(self.review())
        self.assertOk(self.apply())
        after = self.tree()
        raw = after.pop("terms/combat.json")
        self.original.pop("terms/combat.json")
        self.assertEqual(after, self.original)
        self.assertEqual(raw.count(b"\n"), raw.count(b"\r\n"))


class InvalidProposalTests(ProposalCase):
    def test_problems_are_reported(self):
        def drop(*path):
            def change(p):
                for key in path[:-1]:
                    p = p[key]
                del p[path[-1]]
            return change

        def put(value, *path):
            def change(p):
                for key in path[:-1]:
                    p = p[key]
                p[path[-1]] = value
            return change

        term, graph_node = ("terms", 0), ("nodes", "wall-slide")
        cases = {
            "unknown top key": (put("x", "path"), "unknown key 'path'"),
            "unknown game key": (put("x", "games", "hollow-knight", "file"), "unknown key 'file'"),
            "unknown term key": (put("x", *term, "file"), "unknown key 'file'"),
            "unknown plan key": (put({"file": 1}, *term, "plan"), "unknown key 'file'"),
            "unknown node key": (put("x", *graph_node, "file"), "unknown key 'file'"),
            "unknown link key": (put("x", *graph_node, "links", 0, "file"), "unknown key 'file'"),
            "unknown evidence key": (put("x", "evidence", 0, "file"), "unknown key 'file'"),
            "unknown extend key": (put(["x"], "extend", "hitstop", "related"), "unknown key"),
            "missing section": (drop("nodes"), "missing 'nodes'"),
            "wrong section type": (put({}, "terms"), "'terms' must be a JSON array"),
            "blank summary": (put(" ", "summary"), "'summary' must be"),
            "bad id type": (put(["x"], *term, "id"), "'id' must be a non-empty string"),
            "path as id": (put("../x", *term, "id"), "'id' must be kebab-case"),
            "no evidence": (put([], "evidence"), "source url of game hollow-knight"),
            "http evidence": (put("http://example.com", "evidence", 0, "url"), "https://"),
            "repeated evidence": (lambda p: p["evidence"].append(p["evidence"][0]), "repeats"),
            "unsupported term": (put("Good talk.", "evidence", 0, "supports"), "'Wall slide'"),
            "unsupported extension": (drop("evidence", 1), "'Hitstop'"),
            "game source absent": (put("https://example.com/b", "games", "hollow-knight", "url"),
                                   "source url of game"),
            "no example": (put([], *term, "examples"), "'examples' needs at least one"),
            "no link": (put([], *graph_node, "links"), "'links' needs at least one"),
            "no technique": (put([], *graph_node, "techniques"), "'techniques' needs at least one"),
            "no test": (put([], *graph_node, "tests"), "'tests' needs at least one"),
            "unknown target": (put("nowhere", *graph_node, "links", 0, "target"), "does not exist"),
            "missing node": (drop(*graph_node), "missing an entry for new term"),
            "node for existing term": (
                lambda p: p["nodes"].update(hitstop=p["nodes"]["wall-slide"]), "not a new term"),
            "existing term": (put("hitstop", *term, "id"), "use 'extend'"),
            "existing game": (put(make_game("Celeste 2", url=URL), "games", "celeste"),
                              "cannot be replaced"),
            "taken alias": (put(["coyote time"], "extend", "hitstop", "aliases"), "already the term"),
            "extend unknown": (put({"phrases": ["x"]}, "extend", "nowhere"), "not an existing term"),
            "extend nothing": (put({"phrases": []}, "extend", "hitstop"), "adds nothing"),
            "extend old phrase": (put(["Make the punch feel heavy"], "extend", "hitstop", "phrases"),
                                  "already has"),
            "extend old alias": (put(["Hit-Pause"], "extend", "hitstop", "aliases"), "already has"),
            "shared phrase": (put(["late jump still works"], *term, "phrases"), "does not lead to"),
            "hidden character": (put("ok‮ko", "summary"), "invisible character"),
            "escape code": (put("ok\x1b[2J", "evidence", 0, "supports"), "invisible character"),
        }
        for name, (change, expected) in cases.items():
            with self.subTest(name):
                self.proposal = copy.deepcopy(make_proposal())
                self.proposal["evidence"].append({"url": URL, "supports": "Uses hitstop."})
                change(self.proposal)
                self.put()
                self.assertRefused(self.check(), expected)
                self.assertRefused(self.review(), expected)
                self.assertFalse(self.sidecar.exists())

    def test_unlinked_game(self):
        self.proposal["games"]["unused"] = make_game("Unused Game", url=URL)
        self.put()
        self.assertRefused(self.check(), "unused is not an example of any term")

    def test_empty_proposal(self):
        self.put(json.dumps({"summary": "x", "games": {}, "terms": [], "nodes": {}, "evidence": []}))
        self.assertRefused(self.check(), "adds nothing")

    def test_unreadable_json(self):
        for text, expected in (
            ("{", "cannot read as JSON"),
            ("[]", "top level"),
            ('{"summary": "a", "summary": "b"}', "duplicate key 'summary'"),
            (json.dumps(self.proposal).replace('"tests":', '"tests": [], "tests":'), "duplicate key"),
        ):
            with self.subTest(expected):
                self.put(text)
                self.assertRefused(self.check(), expected)

    def test_addition_cannot_hijack_an_existing_lookup(self):
        # Naming a term after an existing phrase would take that phrase over.
        self.proposal["extend"]["hitstop"]["aliases"] = ["everything slows down while I aim"]
        self.put()
        self.assertRefused(self.check(), "would no longer find term bullet-time")

    def test_proposal_inside_data_is_refused(self):
        inside = self.data / "terms" / "idea.txt"
        shutil.copy(self.file, inside)
        self.original = self.tree()
        self.assertRefused(self.cli("review", inside, "--verdict", "reject", "--note", "x"),
                           "outside data/")


class ApprovalTests(ProposalCase):
    def test_leftover_review_lock_stops_writers_without_removing_it(self):
        lock = self.file.parent / ".reviews.lock"
        lock.write_bytes(b"existing lock")
        self.assertRefused(self.review(), "another review or apply")
        self.assertRefused(self.apply(), "another review or apply")
        self.assertEqual(lock.read_bytes(), b"existing lock")

    def test_review_cannot_race_another_verdict(self):
        real = proposals._read_review
        attempts = []

        def overlap(path):
            result = real(path)
            if not attempts:
                attempts.append("started")
                attempts.append(self.review("approve"))
            return result

        with mock.patch.object(proposals, "_read_review", overlap):
            self.assertOk(self.review("reject"))
        self.assertRefused(attempts[-1], "another review or apply")
        self.assertRefused(self.review("approve"), "already has a review: reject")
        self.assertEqual(real(self.file)["verdict"], "reject")

    def test_rejection_survives_catalog_updates_and_renamed_copies(self):
        self.assertOk(self.review("reject"))
        self.games["celeste"]["observation"] = "An unrelated change."
        self.save()
        self.original = self.tree()
        self.assertRefused(self.review(), "already has a review: reject")
        other = self.file.with_name("copy.json")
        shutil.copyfile(self.file, other)
        self.assertRefused(self.cli("review", other, "--verdict", "approve", "--note", "Copy."),
                           "identical proposal")
        self.proposal["summary"] += " Revised."
        self.put()
        self.assertOk(self.review())

    def test_apply_needs_a_positive_review(self):
        self.assertRefused(self.apply(), "no review")
        self.assertOk(self.review("reject", "The talk never shows it."))
        self.assertRefused(self.apply(), "The talk never shows it.")
        self.assertRefused(self.review(), "already has a review: reject")

    def test_apply_needs_the_full_matching_digest(self):
        self.assertOk(self.review())
        self.assertRefused(self.apply("0" * 64), "does not match")
        self.assertEqual(self.apply(self.digest()[:12])[0], 2)
        self.assertEqual(self.cli("apply", self.file)[0], 2)

    def test_changed_proposal_needs_a_new_review(self):
        self.assertOk(self.review())
        approved = self.digest()
        self.proposal["summary"] += " Edited."
        self.put()
        self.assertRefused(self.apply(approved), "does not match")
        self.assertRefused(self.apply(), "changed after the review")
        self.assertIn("STALE", self.assertOk(self.check()))
        self.assertOk(self.review())
        self.assertOk(self.apply())

    def test_changed_data_needs_a_new_review(self):
        self.assertOk(self.review())
        self.games["celeste"]["observation"] = "Edited by somebody else."
        self.save()
        self.original = self.tree()
        self.assertRefused(self.apply(), "changed after the review")

    def test_invalid_proposal_can_be_rejected(self):
        self.put("{")
        self.assertOk(self.review("reject", "Not JSON."))

    def test_damaged_review_is_refused(self):
        self.assertOk(self.review())
        good = json.loads(self.sidecar.read_text("utf-8"))
        for bad in ("{", json.dumps({**good, "extra": "x"}), json.dumps({**good, "verdict": "yes"}),
                    json.dumps({**good, "note": ["x"]})):
            with self.subTest(bad[-30:]):
                self.sidecar.write_text(bad, encoding="utf-8")
                self.assertRefused(self.apply(), "idea.json.review.json")
                self.assertRefused(self.review(), "idea.json.review.json")

    def test_note_is_required(self):
        self.assertEqual(self.review(note="  ")[0], 2)
        self.assertEqual(self.cli("review", self.file, "--verdict", "approve")[0], 2)


class WriteSafetyTests(ProposalCase):
    def setUp(self):
        super().setUp()
        self.assertOk(self.review())

    def test_windows_sharing_error_is_retried_but_bounded(self):
        busy = PermissionError("file busy")
        busy.winerror = 32
        real = os.replace
        with mock.patch.object(proposals.time, "sleep") as sleep:
            with mock.patch.object(proposals.os, "replace", side_effect=busy):
                self.assertRefused(self.apply(), "file busy")
            self.assertEqual(sleep.call_count, 3)
            attempts = []

            def once(source, target):
                if not attempts:
                    attempts.append(target)
                    raise busy
                return real(source, target)

            with mock.patch.object(proposals.os, "replace", side_effect=once):
                self.assertOk(self.apply())
            self.assertEqual(sleep.call_count, 4)

    def test_failed_staging_does_not_leave_a_partial_file(self):
        with mock.patch.object(proposals.os, "fsync", side_effect=[None, OSError("disk full")]):
            self.assertRefused(self.apply(), "disk full")
        self.assertOk(self.apply())

    def test_outside_edit_to_a_later_target_survives(self):
        real, theirs = os.replace, b'{"outside": "edit"}'

        def replace(source, target):
            if Path(target).name == "games.json":
                (self.data / "graph.json").write_bytes(theirs)
            real(source, target)

        self.original["graph.json"] = theirs
        with mock.patch.object(proposals.os, "replace", replace):
            self.assertRefused(self.apply(), "keeping the outside edit")

    def test_failure_at_any_file_restores_everything(self):
        real = os.replace
        for failing in range(1, 5):  # games, combat, discoveries, graph
            with self.subTest(failing):
                calls = []

                def replace(source, target):
                    calls.append(target)
                    if len(calls) == failing:
                        raise PermissionError("file is open elsewhere")
                    real(source, target)

                with mock.patch.object(proposals.os, "replace", replace):
                    self.assertRefused(self.apply(), "open elsewhere")
        self.assertOk(self.apply())

    def test_edit_during_validation_is_kept_and_nothing_is_written(self):
        real = proposals._validate

        def validate(raw, files):
            result = real(raw, files)
            self.games["celeste"]["observation"] = "Edited meanwhile."
            self.save()
            self.original = self.tree()
            self.original.pop(proposals.LOCK)
            return result

        with mock.patch.object(proposals, "_validate", validate):
            self.assertRefused(self.apply(), "changed while applying")

    def test_concurrent_edit_of_a_written_file_is_not_overwritten(self):
        real, theirs = os.replace, b'{"someone": "else"}'

        def replace(source, target):
            if Path(target).name == "graph.json":
                (self.data / "games.json").write_bytes(theirs)
                raise PermissionError("busy")
            real(source, target)

        with mock.patch.object(proposals.os, "replace", replace):
            code, _, err = self.apply()
        self.assertEqual(code, 1)
        self.assertIn("could not restore", err)
        after = self.tree()
        self.assertEqual(after.pop("games.json"), theirs)
        self.assertEqual(after.pop(proposals.LOCK), b"")  # Blocks further applies.
        self.original.pop("games.json")
        self.assertEqual(after, self.original)

    def test_only_one_apply_at_a_time(self):
        (self.data / proposals.LOCK).touch()
        self.original = self.tree()
        self.assertRefused(self.apply(), "another apply is running")


class PublishedDataTests(ProposalCase):
    def test_happy_path_on_a_copy_of_the_real_catalog(self):
        with tempfile.TemporaryDirectory() as folder:
            self.data = Path(folder) / "data"
            shutil.copytree(gamedev.DATA_DIR, self.data)
            terms, _ = gamedev.load(self.data)
            graph = gamedev.load_graph(self.data, terms)
            self.proposal = {
                "summary": "Test only.",
                "games": {"zzyzx-test": make_game("Zzyzx Testbed", url=URL)},
                "terms": [make_term("quuxing", "Quuxing", ["frobnicate the zorble twice"],
                                    "Zorbles frobnicate.", examples=["zzyzx-test"],
                                    reviewed=days_ago(0))],
                "nodes": {"quuxing": node(link("interacts", terms[0]["id"]),
                                          techniques=[next(iter(graph["techniques"]))])},
                "evidence": [{"url": URL, "supports": "Explains quuxing."}],
            }
            self.put()
            before = self.tree()
            self.assertOk(self.check())
            self.assertOk(self.review())
            self.assertOk(self.apply())
            changed = {name for name, raw in self.tree().items() if before.get(name) != raw}
            self.assertEqual(changed, {"games.json", "graph.json", "terms/discoveries.json"})
            self.assertEqual(self.ids("frobnicate the zorble twice")[0], "quuxing")


if __name__ == "__main__":
    unittest.main()
