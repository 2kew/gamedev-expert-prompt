"""Exercise publication against a disposable local Git remote only."""
import json
import os
import shutil
import subprocess
import unittest
from unittest.mock import patch

import autopublish as auto
import batches
import gamedev
import proposals
from test_graph import GraphCase
from test_proposals import make_proposal


@unittest.skipUnless(shutil.which("git"), "needs Git")
class PublicationTests(GraphCase):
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
            "        self.assertIn('hollow-knight',pathlib.Path('data/games.json').read_text())\n")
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

    def git(self, *args):
        return auto.git(self.root, *args)

    def unchanged(self):
        self.assertEqual(self.git("rev-parse", "HEAD"), self.original)
        self.assertEqual(proposals._snapshot(self.data), self.before)
        self.assertEqual((self.root / auto.GUIDE).read_text(), "before\n")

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
