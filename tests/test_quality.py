import contextlib
from datetime import date
import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import quality
import research


URL = "https://docs.example.org/move"
GAME = {"run": {"title": "Run!", "url": URL}}
TERM = dict(id="leap", term="Leap", definition="Jump up.", examples=["run"],
            phrases=["go over the fence"], aliases=["jump"])
ROW = dict(term="Leap", definition="Jump up.", request="clear the gap",
           implementation="Apply force", check="See the feet leave the ground")


def claim(text, url=URL):
    return dict(game="Run!", observation=text, url=url)


class QualityTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()

    def test_promotion_duplicates_and_opposite_claims(self):
        yes = claim("You can jump.")
        term = dict(TERM, observations={"run": yes})
        row = dict(ROW, examples=[yes, claim("You cannot jump.", URL + "/2"),
                                  claim("You can jump!", URL + "/3"),
                                  dict(claim("You cannot jump."), game="Run! II")])
        report = quality.audit([term], GAME, [row])
        self.assertEqual(report["stats"]["mirrored_claims"], 1)
        self.assertEqual(report["counts"], {"duplicate_claim": 1, "possible_conflict": 1,
                                             "missing_plan": 1})
        self.assertEqual(report["queue"][0]["kind"], "possible_conflict")
        self.assertEqual(report, quality.audit([term], GAME, [row]))

    def test_names_and_definitions(self):
        result = quality.audit([TERM], GAME, [dict(ROW, term="Jump", check="TODO")])
        self.assertEqual(result["counts"]["name_overlap"], 1)
        self.assertEqual(result["counts"]["duplicate_definition"], 1)
        self.assertEqual(result["counts"]["missing_example"], 2)
        self.assertEqual(result["counts"]["weak_plan"], 1)

    def test_curly_apostrophe_preserves_negation(self):
        row = dict(ROW, examples=[claim("You can jump."), claim("You can’t jump.")])
        report = quality.audit([], GAME, [row])
        self.assertEqual(report["counts"], {"possible_conflict": 1})
        self.assertEqual(quality._signature("Can't jump?"), quality._signature("Can’t jump."))

    def test_bench_cases(self):
        self.assertTrue(quality.plan_issues({}))
        plan = dict(question="How far?", options=["low", "high"], steps=["Run"],
                    interrupts=["Land"], tests=["Run", "Works!"],
                    cases=[dict(when="Press", then="Jump"), dict(when="press", then="Stop")])
        issues = quality.plan_issues(plan)
        self.assertIn("different outcomes for the same trigger", issues)
        self.assertIn("specify an observable result", issues)
        self.assertIn("test repeats a setup step", issues)

    def test_consent_and_exact_coverage(self):
        phrase = "enemies politely wait their turn to attack"
        key, _ = research.record_gap(self.root, phrase, True, date.today())
        research.record_gap(self.root, ROW["request"], True, date.today())
        with mock.patch.object(research, "_read_gap", side_effect=AssertionError):
            self.assertNotIn(key, json.dumps(quality.audit([], {}, [ROW], root=self.root)))
        report = quality.audit([], {}, [ROW], root=self.root, include_gaps=True)
        self.assertEqual(report["stats"]["covered_gaps"], 1)
        self.assertEqual(report["queue"][0]["subject"], key)
        self.assertNotIn(phrase, json.dumps(report))
        path = self.root / ".local" / "gaps" / (key + ".json")
        path.write_text(json.dumps(dict(phrase=phrase, consent=False, recorded="2026-12-17")))
        report = quality.audit([], {}, [ROW], root=self.root, include_gaps=True)
        self.assertEqual(report["stats"]["ignored_gaps"], 1)
        self.assertNotIn(key, json.dumps(report))

    def test_cli_replaces_snapshot_only_when_requested(self):
        path = self.root / ".local" / "quality" / "queue.json"
        with mock.patch.object(quality.gamedev, "load", return_value=([TERM], GAME)), \
                mock.patch.object(quality.vocabulary, "load", return_value=[ROW]), \
                contextlib.redirect_stdout(io.StringIO()) as stdout:
            self.assertEqual(quality.main(["--limit", "0"], self.root), 0)
            self.assertFalse(path.exists())
            self.assertEqual(json.loads(stdout.getvalue())["queue"], [])
            self.assertEqual(quality.main(["--save", "--limit", "0"], self.root), 0)
            snapshot = json.loads(path.read_text())
            self.assertEqual(len(snapshot["queue"]), 3)
            self.assertEqual(quality.run_cycle(self.root, save=True), snapshot)
            with mock.patch.object(Path, "replace", side_effect=OSError):
                with self.assertRaises(OSError):
                    quality.run_cycle(self.root, save=True)
            self.assertEqual(json.loads(path.read_text()), snapshot)
            self.assertFalse((path.parent / ".queue.lock").exists())

    def test_cli_requires_full_opt_in_flags(self):
        with mock.patch.object(quality, "run_cycle") as run, contextlib.redirect_stderr(io.StringIO()):
            for args in (["--i"], ["--on", "docs.example.org"], ["--sav"]):
                with self.subTest(args=args):
                    with self.assertRaises(SystemExit) as error:
                        quality.main(args, self.root)
                    self.assertEqual(error.exception.code, 2)
            run.assert_not_called()

    def test_online_save_does_not_restore_forgotten_gap(self):
        key, _ = research.record_gap(self.root, "enemies politely wait their turn", True, date.today())
        path = self.root / ".local" / "quality" / "queue.json"

        def during_probe(url):
            research.forget_gap(self.root, key)
            quality.run_cycle(self.root, save=True, include_gaps=True)
            self.assertNotIn(key, path.read_text())
            return "200"

        with mock.patch.object(quality.gamedev, "load", return_value=([], GAME)), \
                mock.patch.object(quality.vocabulary, "load", return_value=[]), \
                mock.patch.object(quality, "_probe", side_effect=during_probe) as probe:
            quality.run_cycle(self.root, save=True, include_gaps=True)
            self.assertIn(key, path.read_text())
            report = quality.run_cycle(self.root, save=True, include_gaps=True, online_host="docs.example.org")
        probe.assert_called_once_with(URL)
        self.assertNotIn(key, path.read_text())
        self.assertEqual(json.loads(path.read_text()), report)

    def test_busy_writer_refuses_save_before_gap_read(self):
        research.record_gap(self.root, "enemies politely wait their turn", True, date.today())
        lock = self.root / ".local" / "quality" / ".queue.lock"
        lock.parent.mkdir()
        lock.touch()
        with mock.patch.object(quality.gamedev, "load", return_value=([], {})), \
                mock.patch.object(quality.vocabulary, "load", return_value=[]), \
                mock.patch.object(research, "_read_gap", side_effect=AssertionError), \
                contextlib.redirect_stderr(io.StringIO()) as stderr:
            self.assertEqual(quality.main(["--save", "--include-gaps"], self.root), 1)
        self.assertIn(".queue.lock", stderr.getvalue())
        self.assertTrue(lock.exists())
        self.assertFalse((lock.parent / "queue.json").exists())

    def test_offline_and_explicit_host_sampling(self):
        row = dict(ROW, examples=[claim(str(i), url) for i, url in enumerate([
            URL + "#part", URL + "/2", URL + "/3", URL + "?rev=1",
            "https://other.example.org/test", "https://user:pass@docs.example.org/",
        ])])
        with mock.patch.object(quality, "_probe", return_value="302") as probe:
            report = quality.audit([], GAME, [row])
            probe.assert_not_called()
            self.assertNotIn("pass@", json.dumps(report))
            self.assertEqual(report["counts"]["invalid_source"], 1)
            report = quality.audit([], GAME, [row], online_host="docs.example.org",
                                   sample=1, offset=1)
            probe.assert_called_once_with(URL + "/2")
            self.assertEqual(report["stats"]["eligible"], 3)
            self.assertEqual(report["counts"]["source_review"], 1)
        for options in [dict(sample=21), dict(offset=-1), dict(online_host="127.0.0.1")]:
            with self.assertRaises(ValueError):
                quality.audit([], {}, [], **options)

    def test_refuse_redirected_output_directory(self):
        local = self.root / ".local"
        local.mkdir()
        destination = self.root / "outside"
        destination.mkdir()
        try:
            (local / "quality").symlink_to(destination, target_is_directory=True)
        except OSError:
            self.skipTest("directory symlinks unavailable")
        with mock.patch.object(quality.gamedev, "load", return_value=([], {})), \
                mock.patch.object(quality.vocabulary, "load", return_value=[]):
            with self.assertRaises(research.Refused):
                quality.run_cycle(self.root, save=True)
        self.assertFalse((destination / "queue.json").exists())

    def test_reject_before_dns(self):
        with mock.patch("socket.getaddrinfo", side_effect=AssertionError):
            for url in ["http://example.org", "https://localhost/a", "https://127.0.0.1/",
                        "https://[::1]/", URL + "?key=secret", URL + "%0a", URL + "\n",
                        "https://user@example.org", "https://example.org:443", URL + "a" * 2048]:
                self.assertEqual(quality._head(url), "blocked", url)

    @mock.patch("socket.socket")
    @mock.patch("socket.getaddrinfo")
    def test_mixed_dns_blocked_and_public_ip_pinned(self, resolve, sock):
        def answer(ip):
            return (None, None, None, None, (ip, 443))
        public = answer("93.184.216.34")
        for bad in ("127.0.0.1", "169.254.169.254", "10.1.2.3", "224.0.0.1",
                    "168.63.129.16", "100.64.0.1"):
            resolve.return_value = [public, answer(bad)]
            self.assertEqual(quality._head(URL), "blocked")
        sock.assert_not_called()
        resolve.reset_mock()
        resolve.return_value = [public]
        with mock.patch("ssl.create_default_context") as context:
            wrap = context.return_value.wrap_socket
            conn = wrap.return_value.__enter__.return_value
            stream = conn.makefile.return_value.__enter__.return_value
            stream.readline.return_value = b"HTTP/1.1 302 Found\r\n"
            self.assertEqual(quality._head(URL), "302")
            stream.readline.assert_called_once_with(512)
            resolve.assert_called_once()
            raw = sock.return_value.__enter__.return_value
            raw.connect.assert_called_once_with(("93.184.216.34", 443))
            wrap.assert_called_once_with(raw, server_hostname="docs.example.org")
            conn.sendall.assert_called_once_with(
                b"HEAD /move HTTP/1.1\r\nHost: docs.example.org\r\nConnection: close\r\n\r\n")

    def test_wall_timeout(self):
        with mock.patch("subprocess.run", side_effect=subprocess.TimeoutExpired("probe", 8)) as run:
            self.assertEqual(quality._probe(URL), "unknown")
            self.assertEqual(run.call_args.kwargs["timeout"], 8)


if __name__ == "__main__":
    unittest.main()
