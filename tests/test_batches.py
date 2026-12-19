"""Batch tests use an isolated queue and the small GraphCase catalog."""

import contextlib
import hashlib
import io
import json
import os
import unittest
from unittest import mock

import batches
import gamedev
import proposals
import research
from test_graph import GraphCase
from test_proposals import URL, make_proposal


def extension(alias="strike lag", key="hitstop"):
    return {
        "summary": f"Add wording for {key}.",
        "games": {}, "terms": [], "nodes": {},
        "extend": {key: {"aliases": [alias]}},
        "evidence": [{"url": URL, "supports": f"Demonstrates {key}."}],
    }


class BatchTests(GraphCase):
    def setUp(self):
        super().setUp()
        self.root = self.data.parent
        self.queue = self.root / ".local/proposals"
        self.queue.mkdir(parents=True)
        self.before = proposals._snapshot(self.data)

    def cli(self, *args, tool=batches):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            try:
                code = tool.main(list(map(str, args)), self.root if tool is batches else self.data)
            except SystemExit as error:
                code = error.code
        return code, out.getvalue(), err.getvalue()

    def ok(self, *args, **kwargs):
        code, out, err = self.cli(*args, **kwargs)
        self.assertEqual((code, err), (0, ""))
        return out

    def refused(self, message, *args):
        code, _, err = self.cli(*args)
        self.assertEqual(code, 1, err)
        self.assertIn(message, err)
        self.assertEqual(proposals._snapshot(self.data), self.before)

    def test_queue_file_limits(self):
        path = self.queue / ("a"*81 + ".json")
        path.write_text("{}")
        self.refused("unsafe proposal filename", "preview")
        path.unlink()
        (self.queue / "large.json").write_bytes(b" " * (proposals.MAX_FILE_BYTES + 1))
        self.refused("oversized queue file", "preview")

    def test_applied_before_later_extension(self):
        draft = make_proposal()
        draft["evidence"] += extension()["evidence"]
        self.add("first.json", draft)
        self.ok("apply", "--approve", self.digest())
        self.add("later.json", extension("cling slide", "wall-slide"))
        self.ok("apply", "--approve", self.digest())
        terms, games = gamedev.load(self.data)
        records = ({term["id"]: term for term in terms}, games,
                   gamedev.load_graph(self.data, terms)["nodes"])
        self.assertTrue(research._applied(draft, records))
        records[0]["wall-slide"]["definition"] = "A changed rule."
        self.assertFalse(research._applied(draft, records))

    def add(self, name, proposal, verdict="approve"):
        path = self.queue / name
        path.write_text(json.dumps(proposal), encoding="utf-8")
        if verdict:
            self.ok("review", path, "--verdict", verdict, "--note", f"Checked {name} in the talk.",
                    tool=proposals)
        return path

    def change_approved(self, path, proposal):
        # Simulate tampering with a draft AND its digest to exercise revalidation.
        path.write_text(json.dumps(proposal), encoding="utf-8")
        review = proposals._read_review(path)
        review["proposal_sha256"] = proposals._sha256(path.read_bytes())
        proposals._review_path(path).write_text(json.dumps(review), encoding="utf-8")

    def digest(self, *files):
        return batches.preview(self.root, files)["sha256"]

    def test_preview_then_apply_merged_batch(self):
        proposal = make_proposal()
        proposal["evidence"] += extension()["evidence"]
        a = self.add("a.json", extension())
        b = self.add("b.json", proposal)
        originals = {p: p.read_bytes() for p in self.queue.iterdir()}
        report = json.loads(self.ok("preview", "--json"))
        manifest = report["manifest"]
        digest = report["sha256"]
        raw = json.dumps(manifest, sort_keys=True, separators=(",", ":")).encode("ascii")
        self.assertEqual(hashlib.sha256(raw).hexdigest(), digest)
        self.assertEqual(digest, self.digest(b, ".local/proposals/a.json"))
        self.assertEqual(manifest["data_sha256"], proposals._data_digest(self.before))
        self.assertEqual(manifest["counts"], {"drafts": 2, "games": 1, "terms": 1, "nodes": 1,
                                             "extend": 1, "evidence": 3})
        self.assertEqual(manifest["drafts"][1]["terms"], ["wall-slide"])
        self.assertEqual(manifest["drafts"][1]["evidence"], proposal["evidence"])
        self.assertEqual(manifest["drafts"][0]["review"], proposals._read_review(a))
        text = self.ok("preview")
        for item in [digest, "wall-slide", "Checked a.json", URL, "impact freeze",
                     *(proposals._sha256(raw) for raw in originals.values())]:
            self.assertIn(item, text)
        self.assertEqual(proposals._snapshot(self.data), self.before)
        self.ok("apply", "a.json", "b.json", "--approve", digest)
        after = proposals._snapshot(self.data)
        self.assertEqual(manifest["changes"], {k: proposals._sha256(v) for k, v in after.items()
                                              if self.before.get(k) != v})
        terms, games = gamedev.load(self.data)
        self.assertIn("wall-slide", gamedev.load_graph(self.data, terms)["nodes"])
        self.assertIn("hollow-knight", games)
        self.assertEqual(next(t["aliases"] for t in terms if t["id"] == "hitstop"),
                         ["hit pause", "strike lag", "impact freeze"])
        self.assertEqual(originals, {p: p.read_bytes() for p in self.queue.iterdir()})
        self.assertIsNone(self.digest())
        self.before = after
        self.refused("does not match", "apply", "--approve", digest)

    def test_empty_queue_and_skips_are_explicit(self):
        self.queue.rmdir()
        self.assertIsNone(self.digest())
        self.assertFalse(self.queue.exists())
        self.queue.mkdir()
        self.add("a.json", extension(), None)
        self.add("b.json", {}, "reject")
        stale = self.add("c.json", extension())
        stale.write_bytes(stale.read_bytes() + b" ")
        self.add("d.json", extension("hit delay"))
        report = batches.preview(self.root)
        self.assertEqual(report["manifest"]["counts"]["drafts"], 1)
        for i, reason in enumerate(("pending", "rejected", "stale")):
            item = report["skipped"][i]
            self.assertEqual(item["reason"], reason)
            self.refused(reason, "preview", "d.json", item["file"])
            self.refused(reason, "apply", item["file"], "--approve", report["sha256"])
        self.ok("apply", "--approve", report["sha256"])

    def test_approval_binds_membership_file_and_review_bytes(self):
        a = self.add("a.json", extension())
        digest = self.digest()
        self.add("b.json", extension("hit delay"))
        self.refused("does not match", "apply", "--approve", digest)
        self.refused("does not match", "apply", "b.json", "--approve", digest)
        self.assertEqual(self.cli("apply", "--approve", digest[:8])[0], 2)
        self.assertEqual(self.cli("apply")[0], 2)
        self.assertEqual(self.digest(a), digest)
        review = proposals._review_path(a)
        review.write_bytes(review.read_bytes() + b" ")
        self.refused("does not match", "apply", a, "--approve", digest)
        digest = self.digest()
        a.write_bytes(a.read_bytes() + b" ")
        self.refused("does not match", "apply", "--approve", digest)
        value = proposals._read_review(a)
        review.write_text(json.dumps({**value, "proposal_sha256": "invalid"}), encoding="utf-8")
        self.refused("not a valid review", "preview")
        review.write_bytes(b"{")
        self.refused("cannot read", "preview")

    def test_catalog_changes_expire_approvals(self):
        a = self.add("a.json", extension())
        digest = self.digest()
        self.games["celeste"]["observation"] += " Edited."
        self.save()
        self.before = proposals._snapshot(self.data)
        self.refused("stale", "apply", a, "--approve", digest)
        self.assertIsNone(self.digest())

    def test_refuses_rejected_copy_even_if_original_draft_is_gone(self):
        a = self.add("a.json", extension())
        digest = self.digest()
        self.add("copy.json", extension(), "reject").unlink()
        self.refused("identical proposal", "preview", a)
        self.refused("identical proposal", "apply", "--approve", digest)

    def test_collisions_and_normalized_duplicates(self):
        self.add("a.json", extension())
        self.add("b.json", extension("strike-lag"))
        self.refused("conflicting hitstop", "preview")
        self.add("c.json", extension("strike lag", "i-frames"))
        self.refused("already the term", "preview", "a.json", "c.json")
        proposal = make_proposal()
        proposal["evidence"] += extension()["evidence"]
        self.add("d.json", proposal)
        self.add("e.json", proposal)
        self.refused("conflicting games", "preview", "d.json", "e.json")

    def test_individual_support_and_references_cannot_be_borrowed(self):
        proposal = make_proposal()
        proposal["evidence"] += extension()["evidence"]
        self.add("a.json", proposal)
        b = self.add("b.json", extension())
        self.change_approved(b, {**extension(), "evidence": []})
        self.refused("no 'supports'", "preview")
        bad = extension(key="i-frames")
        bad["extend"]["i-frames"]["examples"] = ["hollow-knight"]
        self.change_approved(b, bad)
        self.refused("depends on another draft", "preview")
        self.change_approved(b, {**extension(), "extra": True})
        self.refused("unknown key", "preview")

    def test_selection_stays_in_the_queue(self):
        a = self.add("a.json", extension())
        self.refused("duplicate selection", "preview", a, "a.json")
        self.refused("missing proposal", "preview", "missing.json")
        for path in (self.root / "a.json", "../a.json", "other/a.json",
                     ".local/proposals/../proposals/a.json", proposals._review_path(a)):
            self.refused("expected a proposal", "preview", path)
        os.link(a, self.root / "outside.json")
        self.refused("link", "preview")

    def test_review_and_catalog_links(self):
        a = self.add("a.json", extension())
        digest = self.digest()
        outside = self.root / "outside.json"
        for path in (proposals._review_path(a), self.data / "games.json"):
            os.link(path, outside)
            self.refused("link", "apply", "--approve", digest)
            outside.unlink()

    def test_shared_locks_and_write_failure(self):
        proposal = make_proposal()
        proposal["evidence"] += extension()["evidence"]
        self.add("a.json", proposal)
        self.add("b.json", extension())
        command = ("apply", "--approve", self.digest())
        for path in (self.queue / ".reviews.lock", self.data / proposals.LOCK):
            path.touch()
            self.refused("another", *command)
            path.unlink()
        replace = proposals._replace

        def fail_once(path):
            if path.name == "graph.json":
                raise PermissionError("write failed")
            replace(path)

        with mock.patch.object(proposals, "_replace", fail_once):
            self.refused("write failed", *command)
        self.assertFalse(list(self.root.rglob("*.tmp")))
        self.assertFalse(list(self.root.rglob("*.lock")))

    def test_outside_review_change_during_commit_rolls_back(self):
        review = proposals._review_path(self.add("a.json", extension()))
        digest = self.digest()
        commit = proposals._commit

        def concurrent_edit(*args):
            commit(*args)
            review.write_bytes(review.read_bytes() + b" ")

        with mock.patch.object(proposals, "_commit", concurrent_edit):
            self.refused("changed during the write", "apply", "--approve", digest)

    def test_hundred_drafts_share_one_lookup_pass(self):
        for i in range(100):
            self.add(f"draft-{i}.json", extension(f"strike lag {i}"))
        with mock.patch.object(proposals, "_check_lookups", wraps=proposals._check_lookups) as check:
            report = batches.preview(self.root)
        self.assertEqual(report["manifest"]["counts"]["drafts"], 100)
        self.assertEqual(check.call_count, 1)
        self.ok("apply", "--approve", report["sha256"])
        terms, _ = gamedev.load(self.data)
        self.assertEqual(len(next(t["aliases"] for t in terms if t["id"] == "hitstop")), 101)


if __name__ == "__main__":
    unittest.main()
