"""Exercise publication against a disposable local Git remote only."""
import json
import os
import shutil
import subprocess
import unittest
from unittest.mock import patch

import autopublish as auto
import batches
import evidence
import gamedev
import proposals
import vocabulary
from test_graph import GraphCase
from test_proposals import make_proposal


@unittest.skipUnless(shutil.which("git"), "needs Git")
class RepositoryCase(GraphCase):
    def setUp(self):
        super().setUp()
        # Ignore calling repo environment, global hooks and URL rewrites in this fixture.
        env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
        env.update(GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1", GIT_ALLOW_PROTOCOL="file")
        isolated = patch.dict(os.environ, env, clear=True)
        isolated.start()
        self.addCleanup(isolated.stop)
        root = self.root = self.data.parent.resolve()
        self.remote = root / ".local/test.git"
        self.queue = root / batches.QUEUE
        self.queue.mkdir(parents=True)
        self.write("terms/discoveries.json", [])
        (root / ".gitignore").write_text("/.local/\n*.proposal.tmp\n/data/.proposals.lock\n/data/terms/private.json\n")
        (root / "web").mkdir()
        (root / auto.GUIDE).write_text("before\n")
        (root / "tests").mkdir()
        (root / "tests/test_fixture.py").write_text(
            "import unittest, pathlib\nclass Fixture(unittest.TestCase):\n"
            "    def test_copy(self):\n"
            "        self.assertFalse(pathlib.Path('.local').exists())\n"
            "        self.assertTrue('hollow-knight' in pathlib.Path('data/games.json').read_text() or "
            "any(pathlib.Path('vocabulary/evidence').glob('*.json')))\n")
        (root / "vocabulary").mkdir()
        (root / "vocabulary/test.md").write_text("\n".join((
            "# Vocabulary", vocabulary.GLOSSARY, "## Movement",
            vocabulary.FULL_HEADER, vocabulary.FULL_DIVIDER,
            "| Sprint | Run faster. | Run at higher speed. | Increase the speed cap. | Time the same route. | Walk |",
            "| Walk | Slow me down. | Travel at walking speed. | Lower the speed cap. | Check gentle stick input. | Sprint |",
        )))
        (root / "gamedev.py").write_text("pass\n")
        (root / "vocabulary.py").write_text("pass\n")
        (root / "build_guide.py").write_text(
            "from pathlib import Path\nPath('web/catalog.js').write_text('after\\n')\n")
        self.git("init", "-b", "main")
        self.git("config", "core.autocrlf", "true")
        self.git("config", "user.email", "fixture@example.invalid")
        self.git("config", "user.name", "Test")
        self.git("add", ".")
        self.git("commit", "-m", "Seed fixture")
        self.git("init", "--bare", str(self.remote))
        self.git("remote", "add", "origin", str(self.remote))
        self.git("push", "origin", "main")
        self.original = self.git("rev-parse", "HEAD")
        self.before = proposals._snapshot(self.data)

    def git(self, *args):
        return auto.git(self.root, *args)

    def unchanged(self):
        self.assertEqual(self.git("rev-parse", "HEAD"), self.original)
        self.assertEqual(proposals._snapshot(self.data), self.before)
        self.assertEqual((self.root / auto.GUIDE).read_text(), "before\n")


class PublicationTests(RepositoryCase):
    def setUp(self):
        super().setUp()
        draft = make_proposal()
        draft["extend"]["hitstop"] = {"examples": ["hollow-knight"]}
        game = draft["games"]["hollow-knight"]
        draft["evidence"][0]["supports"] = f"Hollow Knight shows Wall slide and Hitstop. {game['observation']}"
        self.file = self.queue / "approved.json"
        self.save_review(draft)

    def save_review(self, draft):
        self.file.write_text(json.dumps(draft))
        proposals._review_path(self.file).write_text(json.dumps(dict(
            proposal_sha256=proposals._sha256(self.file.read_bytes()),
            data_sha256=proposals._data_digest(self.before),
            verdict="approve", reviewed_at="2026-01-01", note="Fixture evidence")))
        self.digest = batches.preview(self.root)["sha256"]

    def test_local_remote_and_replay(self):
        with self.assertRaisesRegex(ValueError, "disabled"):
            auto.publish(self.root, self.digest)
        auto.enable(self.root)
        with self.assertRaisesRegex(ValueError, "digest"):
            auto.publish(self.root, "0"*64)
        self.unchanged()
        result = auto.publish(self.root, self.digest)
        self.assertEqual(self.git("ls-remote", "origin", "refs/heads/main").decode().split()[0], result)
        self.assertEqual(self.git("status", "--porcelain"), b"")
        self.assertIn(self.digest, self.git("log", "-1", "--format=%B").decode())
        self.assertIn("hollow-knight", gamedev.load(self.data)[1])
        with self.assertRaises(ValueError):
            auto.publish(self.root, self.digest)
        auto.main(["disable"], self.root)
        self.assertFalse(auto.config(self.root).exists())

    def test_stale_dirty_and_changed_destination(self):
        auto.enable(self.root)
        self.file.write_bytes(self.file.read_bytes()+b" ")
        with self.assertRaisesRegex(ValueError, "digest"):
            auto.publish(self.root, self.digest)
        (self.root / "unrelated").touch()
        with self.assertRaisesRegex(ValueError, "clean"):
            auto.publish(self.root, self.digest)
        self.git("remote", "set-url", "origin", "different.git")
        with self.assertRaisesRegex(ValueError, "origin changed"):
            auto.publish(self.root, self.digest)
        self.unchanged()

    def test_rejected_or_incomplete_evidence(self):
        auto.enable(self.root)
        draft = json.loads(self.file.read_bytes())
        draft["evidence"][0]["supports"] = "Wall slide and Hitstop."
        self.save_review(draft)
        with self.assertRaisesRegex(ValueError, "observation"):
            auto.publish(self.root, self.digest)
        sidecar = proposals._review_path(self.file)
        review = json.loads(sidecar.read_bytes())
        review["verdict"] = "reject"
        sidecar.write_text(json.dumps(review))
        with self.assertRaisesRegex(ValueError, "digest"):
            auto.publish(self.root, self.digest)
        self.unchanged()

    def test_failed_validation_or_disabled_mid_run(self):
        auto.enable(self.root)
        with patch.object(auto, "exercise", side_effect=subprocess.CalledProcessError(1, "test")):
            self.assertRaises(subprocess.CalledProcessError, auto.publish, self.root, self.digest)
        self.unchanged()
        def disable(*unused):
            auto.main(["disable"], self.root)
            return b"new"
        with patch.object(auto, "exercise", side_effect=disable):
            self.assertRaisesRegex(ValueError, "disabled", auto.publish, self.root, self.digest)
        self.unchanged()

    def test_extra_ignored_file_is_not_part_of_the_committed_catalog(self):
        auto.enable(self.root)
        self.write("terms/private.json", [])
        self.before = proposals._snapshot(self.data)
        self.save_review(json.loads(self.file.read_bytes()))
        self.assertRaisesRegex(ValueError, "committed files", auto.publish, self.root, self.digest)
        self.unchanged()

    def test_private_source_parameters(self):
        auto.enable(self.root)
        draft = json.loads(self.file.read_bytes())
        for address in ("example.org/a?token=PRIVATE", "example.org/a#PRIVATE", "example.org:80/a"):
            url = "https://" + address
            draft["games"]["hollow-knight"]["url"] = draft["evidence"][0]["url"] = url
            self.save_review(draft)
            with self.assertRaisesRegex(ValueError, "public HTTPS") as caught:
                auto.prepare(self.root, self.digest)
            self.assertNotIn("PRIVATE", str(caught.exception))
        self.unchanged()

    def test_extra_evidence_needs_a_public_url(self):
        draft = json.loads(self.file.read_bytes())
        draft["evidence"].append({"url": "https://other.example/a?token=PRIVATE", "supports": "Hitstop"})
        self.save_review(draft)
        self.assertRaisesRegex(ValueError, "public HTTPS", auto.prepare, self.root, self.digest)
        self.unchanged()

    def test_evidence_must_name_the_term_at_the_same_source(self):
        draft = json.loads(self.file.read_bytes())
        draft["evidence"][0]["supports"] = draft["evidence"][0]["supports"].replace("Hitstop", "something")
        draft["evidence"].append({"url": "https://other.example/a", "supports": "Hitstop"})
        self.save_review(draft)
        self.assertRaisesRegex(ValueError, "illustrated term", auto.prepare, self.root, self.digest)
        self.unchanged()

    def test_failed_guide_install_restores_data(self):
        auto.enable(self.root)
        replace = proposals._replace
        def fail_guide(target):
            if target == self.root / auto.GUIDE:
                raise OSError("Guide unavailable")
            replace(target)
        with patch.object(auto, "exercise", return_value=b"new\n"), patch.object(
                proposals, "_replace", side_effect=fail_guide):
            self.assertRaisesRegex(OSError, "Guide unavailable", auto.publish, self.root, self.digest)
        self.unchanged()

    def interrupted(self, hook, message):
        auto.enable(self.root)
        git = auto.git
        def intercept(root, *args, **kwargs):
            hook(git, args)
            return git(root, *args, **kwargs)
        with patch.object(auto, "exercise", return_value=b"new\n"), patch.object(
                auto, "git", side_effect=intercept):
            self.assertRaisesRegex(ValueError, message, auto.publish, self.root, self.digest)
        self.assertEqual(self.git("ls-remote", "origin", "refs/heads/main").split()[0], self.original.strip())

    def test_changed_review_before_commit(self):
        def change(git, args):
            if args[0] == "read-tree":
                proposals._review_path(self.file).unlink()
        self.interrupted(change, "reviews changed")
        self.assertEqual(self.git("rev-parse", "HEAD"), self.original)

    def test_changed_file_does_not_enter_local_commit(self):
        def change(git, args):
            if args[0] == "commit":
                (self.root / auto.GUIDE).write_text("unrelated change\n")
                git(self.root, "add", auto.GUIDE)
        self.interrupted(change, "read-tree failed")
        self.assertEqual(self.git("show", "HEAD:" + auto.GUIDE), b"new\n")
        self.assertEqual(self.git("show", ":" + auto.GUIDE), b"unrelated change\n")

    def test_staged_edit_survives_private_add(self):
        def change(git, args):
            if args[0] == "add":
                path = self.root / auto.GUIDE
                raw = path.read_bytes()
                path.write_text("save my staged edit\n")
                git(self.root, "add", auto.GUIDE)
                path.write_bytes(raw)
        self.interrupted(change, "read-tree failed")
        self.assertEqual(self.git("show", ":" + auto.GUIDE), b"save my staged edit\n")

    def test_disable_during_final_remote_check(self):
        def revoke(git, args):
            if args[0] == "ls-remote" and args[2] != "origin":
                (self.root / ".local" / auto.POLICY).unlink()
        self.interrupted(revoke, "disabled")

    def test_failed_push_stops_replay_with_outgoing_commit(self):
        def offline(git, args):
            if args[0] == "push":
                self.assertEqual(args[2], str(self.remote))
                raise ValueError("Unavailable")
        self.interrupted(offline, "Unavailable")
        self.assertNotEqual(self.git("rev-parse", "HEAD"), self.original)
        self.assertRaisesRegex(ValueError, "Remote branch differs", auto.publish, self.root, self.digest)

class EvidenceTests(RepositoryCase):
    def setUp(self):
        super().setUp()
        self.packet = self.root / evidence.QUEUE / "evidence-sprint.json"
        self.packet.parent.mkdir()
        self.entry = dict(term="Sprint", game="Test Runner", url="https://example.org/manual#run",
                          locator="Movement", kind="behavior", reviewed="2025-01-01",
                          observation="Holding the shoulder button makes the runner sprint.")
        self.packet.write_bytes(evidence.encode({"records": [self.entry]}))
        self.sha = evidence.preview(self.root, "sprint", require_review=False)["packet_sha256"]
        auto.enable(self.root)

    def authorize(self):
        evidence.main(["enable"], self.root)
        evidence.review(self.root, "sprint", self.sha, "approve", "Private fixture note")
        self.batch = evidence.preview(self.root, "sprint")["batch_sha256"]

    def test_atlas_changes_invalidate_snapshot_and_reject_invalid_parent(self):
        directory = self.root / "research"
        directory.mkdir(exist_ok=True)
        before = evidence.snapshot(self.root)
        path = directory / "atlas.json"
        path.write_text("{}", encoding="utf8")
        self.assertNotEqual(before, evidence.snapshot(self.root))
        path.unlink()
        directory.rmdir()
        directory.write_text("not a folder", encoding="utf8")
        with self.assertRaisesRegex(gamedev.DataError, "unsafe"):
            evidence.snapshot(self.root)

    def test_verified_evidence_only(self):
        with self.assertRaisesRegex(ValueError, "disabled"):
            evidence.publish(self.root, "sprint", self.sha)
        self.assertRaisesRegex(ValueError, "approval", evidence.preview, self.root, "sprint")
        self.authorize()
        self.assertRaisesRegex(ValueError, "verdict", evidence.publish, self.root, "sprint", self.sha)
        self.unchanged()
        result = evidence.publish(self.root, "sprint", self.batch)
        self.assertEqual(self.git("ls-remote", "origin", "refs/heads/main").decode().split()[0], result)
        self.assertEqual(self.git("status", "--porcelain"), b"")
        paths = self.git("diff", "--name-only", "HEAD^", "HEAD").decode().splitlines()
        self.assertEqual(len(paths), 2)
        self.assertIn(auto.GUIDE, paths)
        files = vocabulary.evidence_paths(self.root / "vocabulary")
        self.assertEqual(len(files), 1)
        self.assertEqual(json.loads(files[0].read_bytes()), [self.entry])
        self.assertEqual(proposals._snapshot(self.data), self.before)
        self.assertRaises(gamedev.DataError, evidence.publish, self.root, "sprint", self.batch)

    def test_rejection_survives_reformatting(self):
        evidence.review(self.root, "sprint", self.sha, "reject", "Wrong edition.")
        self.packet.write_bytes(self.packet.read_bytes() + b" ")
        _, changed, _ = evidence.load_packet(self.root, "sprint")
        self.assertRaisesRegex(ValueError, "rejected", evidence.review, self.root, "sprint",
                               changed, "approve", "Changed only spaces")
        self.packet.write_bytes(evidence.encode({"records": [self.entry, dict(self.entry, term="Walk")]}))
        _, changed, _ = evidence.load_packet(self.root, "sprint")
        self.assertRaisesRegex(ValueError, "rejected", evidence.review, self.root, "sprint",
                               changed, "approve", "Added another record")

    def test_clean_merge_in_progress_blocks_local_commit(self):
        self.authorize()
        (self.root / ".git/MERGE_HEAD").write_bytes(self.original)
        self.assertRaisesRegex(ValueError, "Unfinished Git operation", evidence.publish,
                               self.root, "sprint", self.batch)
        self.unchanged()

    def test_no_overflow_traversal_or_forged_approval(self):
        self.assertRaises(ValueError, evidence.load_packet, self.root, "../sprint")
        self.assertRaises(ValueError, evidence.review, self.root, "sprint", "0"*64, "approve", "Check")
        self.packet.write_bytes(evidence.encode({"records": [self.entry]*46}))
        self.assertRaisesRegex(ValueError, "45", evidence.load_packet, self.root, "sprint")

    def test_stale_and_dirty(self):
        self.authorize()
        folder = self.root / "vocabulary"
        (folder / "test.md").write_bytes((folder / "test.md").read_bytes() + b"\n")
        self.assertRaisesRegex(ValueError, "approval", evidence.preview, self.root, "sprint")
        self.assertRaisesRegex(ValueError, "clean", evidence.publish, self.root, "sprint", self.batch)
        self.unchanged()

    def test_revoked_grant_and_changed_verdict(self):
        self.authorize()
        def revoke(*args, **kwargs):
            evidence.main(["disable"], self.root)
            return b"new\n"
        with patch.object(auto, "exercise", side_effect=revoke):
            self.assertRaisesRegex(ValueError, "disabled", evidence.publish, self.root, "sprint", self.batch)
        self.unchanged()
        evidence.main(["enable"], self.root)
        sidecar = evidence.review_file(self.root, self.sha)
        sidecar.write_bytes(sidecar.read_bytes() + b" ")
        self.assertRaisesRegex(ValueError, "verdict", evidence.publish, self.root, "sprint", self.batch)
        self.unchanged()

    def test_veto_preserves_first_review_and_stops_repackaging(self):
        self.authorize()
        original = evidence.review_file(self.root, self.sha).read_bytes()
        evidence.review(self.root, "sprint", self.sha, "reject", "Wrong edition on final check")
        self.assertEqual(evidence.review_file(self.root, self.sha).read_bytes(), original)
        self.assertRaisesRegex(ValueError, "rejected", evidence.publish, self.root, "sprint", self.batch)
        self.packet.write_bytes(evidence.encode({"records": [dict(self.entry, locator="Elsewhere")]}))
        _, changed, _ = evidence.load_packet(self.root, "sprint")
        self.assertRaisesRegex(ValueError, "rejected", evidence.review, self.root, "sprint",
                               changed, "approve", "Same observation")
        self.unchanged()

    def test_invalid_private_date_does_not_reach_stderr(self):
        import contextlib
        import io
        self.authorize()
        path = evidence.review_file(self.root, self.sha)
        record = json.loads(path.read_bytes())
        record["reviewed"] = "PRIVATE_MARKER"
        path.write_bytes(evidence.encode(record))
        log = io.StringIO()
        with contextlib.redirect_stderr(log), self.assertRaises(SystemExit):
            evidence.main(["preview", "sprint"], self.root)
        self.assertNotIn("PRIVATE_MARKER", log.getvalue())

    def test_revocation_inside_last_snapshot(self):
        self.authorize()
        snapshot = evidence.snapshot
        def revoke(root, omit=None):
            if self.git("rev-parse", "HEAD") != self.original:
                (root / ".local" / auto.POLICY).unlink()
            return snapshot(root, omit)
        with patch.object(auto, "exercise", return_value=b"new\n"), patch.object(
                evidence, "snapshot", side_effect=revoke):
            self.assertRaisesRegex(ValueError, "disabled", evidence.publish, self.root, "sprint", self.batch)
        self.assertEqual(self.git("ls-remote", "origin", "refs/heads/main").split()[0], self.original.strip())

    def test_failed_evidence_install_rolls_back(self):
        self.authorize()
        with patch.object(auto, "exercise", return_value=b"new\n"), patch.object(
                proposals, "_replace", side_effect=OSError("Guide locked")):
            self.assertRaisesRegex(OSError, "Guide locked", evidence.publish, self.root, "sprint", self.batch)
        self.unchanged()
        self.assertEqual(vocabulary.evidence_paths(self.root / "vocabulary"), [])
