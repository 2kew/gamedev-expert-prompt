import hashlib
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import codex_retrieval
import evaluate


class CodexRetrievalTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.folder = Path(directory.name) / "batch"
        self.rows = [
            dict(term="Roots", topic="Garden", definition="Grass spreads.",
                 implementation="Advance the border.", check="Inspect the soil.",
                 request="secret garden", note={"phrases": ["secret words"]}),
            dict(term="Dart", topic="Archery", definition="A small missile.",
                 implementation="Cast a ray.", check="Hit the target.",
                 request="secret bow", examples=[{"game": "secret game"}]),
            dict(term="Proposal", topic="Draft", request="secret fallback"),
        ]
        self.records = codex_retrieval.catalog(self.rows)

    def test_snapshot_has_no_request_channel_or_source_order(self):
        self.assertEqual(self.records, codex_retrieval.catalog(reversed(self.rows)))
        self.assertEqual(list(self.records), ["A000", "A001"])
        before = codex_retrieval.files(self.records)
        self.assertNotIn("secret", str(before))
        for row in self.rows:
            row.update(request="poison", phrases=["poison"], future_field="poison")
        self.assertEqual(before, codex_retrieval.files(codex_retrieval.catalog(self.rows)))

    def test_live_browsing_and_comparison_use_the_same_records(self):
        with patch("vocabulary.load", return_value=self.rows), patch("sys.stdout", new_callable=io.StringIO) as out:
            self.assertEqual(codex_retrieval.main(["menu", "GAR", "oot"]), 0)
            self.assertEqual(out.getvalue(), "#Garden\nA001 Roots\n")
            out.seek(0)
            out.truncate()
            self.assertEqual(codex_retrieval.main(["show", "A001", "A000"]), 0)
            self.assertEqual(json.loads(out.getvalue()), self.records)
            with patch("sys.stderr"), self.assertRaises(SystemExit):
                codex_retrieval.main(["show", "A002"])

    def prepare(self):
        codex_retrieval.export(self.folder, self.records, questions=["secret garden", "secret bow"])
        self.answers = self.folder / "answers.txt"
        self.answers.write_text("1 A001\n2 A000\n", encoding="utf8")

    def test_complete_grading_and_candidate_reuse(self):
        self.prepare()
        self.assertEqual(evaluate.codex_score(self.rows, self.folder)["blind_first"], 2)
        self.answers.write_text("1 A001\n2 A001\n", encoding="utf8")
        result = evaluate.codex_score(self.rows, self.folder)
        self.assertEqual((result["requests"], result["blind_first"]), (2, 1))
        with self.assertRaises(FileExistsError):
            codex_retrieval.export(self.folder, self.records)
        self.assertEqual(result, evaluate.codex_score(self.rows, self.folder))

    def test_digests_use_raw_bytes_even_with_windows_newlines(self):
        self.prepare()
        data = b"1 A001\r\n2 A000\r\n"
        self.answers.write_bytes(data)
        result = evaluate.codex_score(self.rows, self.folder)
        self.assertEqual(result["answers_sha256"], hashlib.sha256(data).hexdigest())
        self.assertEqual(result["blind_first"], 2)

    def test_reject_missing_extra_repeated_or_invalid_decisions(self):
        self.prepare()
        for bad in ("", "1 A001", "1 A001\n2 A000\n3 A000", "1 A000\n1 A001",
                    "2 A000\n1 A001", "1 A002\n2 A000", "1 A001 A000\n2 A000"):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                self.answers.write_text(bad, encoding="utf8")
                evaluate.codex_score(self.rows, self.folder)

    def test_reject_changed_questions_and_stale_catalog(self):
        self.prepare()
        for name, changed in (("questions.txt", "1 secret garden\n2 secret garden\n"),
                              ("questions.txt", "1 secret garden\n2 substituted\n"),
                              ("menu.txt", "altered"), ("corpus.json", "{}")):
            path = self.folder / name
            initial = path.read_bytes()
            path.write_text(changed, encoding="utf8")
            with self.subTest(name=name), self.assertRaises(ValueError):
                evaluate.codex_score(self.rows, self.folder)
            path.write_bytes(initial)

    def test_codex_gate_is_explicit_and_keeps_offline_score_and_strict_checks(self):
        report = dict(total=dict(requests=10, replay=10, blind_first=2), designs=dict(failures=[]),
                      integrated=dict(failures=[]), codex=dict(requests=10, blind_first=10))
        args = ["--require-blind-90", "--codex-run", "batch"]
        with patch("evaluate._report", return_value=report), patch("builtins.print") as out:
            self.assertEqual(evaluate.main(args), 0)
            scored = json.loads(out.call_args.args[0])
            self.assertEqual(scored["total"]["blind_first"], 2)
            self.assertEqual(scored["blind_gate"], dict(method="codex", minimum_correct=10, passed=True))
            self.assertEqual(evaluate.main(["--require-blind-90"]), 1)
            report["total"]["replay"] = 9
            self.assertEqual(evaluate.main(args), 1)
            report["total"]["replay"] = 10
            report["codex"]["blind_first"] = 9
            self.assertEqual(evaluate.main(args), 1)
            with patch("sys.stderr"), self.assertRaises(SystemExit):
                evaluate.main(args + ["--limit", "1"])
