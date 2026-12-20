import copy
import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

import agent_benchmark as bench


TASKS = [dict(id="one", query="Jump?", fixture="Engine 1"), dict(id="two", query="Turn?", fixture="")]
BASE = [dict(id="one", answer="old 1", tokens=0, cost=3), dict(id="two", answer="old 2", elapsed_s=6)]
NEW = [dict(id="two", answer="new 2", elapsed_s=0, cost=4), dict(id="one", answer="new 1", tokens=6)]


def grade(task, preference="A"):
    return dict(id=task, A=dict.fromkeys(bench.METRICS, 4), B=dict.fromkeys(bench.METRICS, 0),
                preference=preference, reason="Specific project evidence")


def ballot(packet, *rows):
    return dict(packet_id=packet["packet_id"], ratings=list(rows))


class AgentBenchmarkTests(unittest.TestCase):
    def setUp(self):
        with patch.object(bench.secrets, "randbelow", side_effect=[0, 1]):
            self.packet, self.key = bench.prepare(TASKS, BASE, NEW)

    def test_packet_is_blind_and_answers_are_matched_by_id(self):
        self.assertEqual(set(self.packet), {"packet_id", "pairs"})
        self.assertEqual(self.packet["pairs"], [dict(TASKS[0], A="old 1", B="new 1"),
                                                dict(TASKS[1], A="new 2", B="old 2")])
        with patch.object(bench.secrets, "randbelow", side_effect=[0, 1]):
            other, _ = bench.prepare(TASKS, BASE, NEW)
        self.assertNotEqual(self.packet["packet_id"], other["packet_id"])

    def test_reverse_mapping_preference_and_means(self):
        first = grade("one", "B")
        first["B"]["correctness"] = 3
        grades = ballot(self.packet, grade("two"), first)
        report = bench.score(self.packet, self.key, grades)
        self.assertTrue(report["coverage"]["complete"])
        self.assertEqual(report["preferences"], dict(baseline=0, candidate=2, tie=0))
        self.assertEqual(report["metrics"]["correctness"], dict(n=2, baseline=2, candidate=3.5, delta=1.5))
        self.assertEqual(report["metrics"]["teaching"]["delta"], 0)
        self.assertEqual([r["candidate_side"] for r in report["results"]], ["B", "A"])
        self.assertEqual(report["results"][0]["candidate"]["regressions"], 0)
        self.assertEqual(report["results"][1]["candidate"]["regressions"], 4)
        self.assertEqual(report["results"][0]["reason"], first["reason"])

    def test_runtime_uses_pairwise_overlap_including_zero_independent_of_grades(self):
        report = bench.score(self.packet, self.key, ballot(self.packet, grade("one", "tie")))
        self.assertEqual(report["preferences"]["tie"], 1)
        self.assertEqual(report["coverage"]["missing_grades"], ["two"])
        self.assertFalse(report["coverage"]["complete"])
        self.assertEqual(report["metrics"]["project_fit"]["n"], 1)
        self.assertEqual(report["runtime"]["elapsed_s"]["delta"], -6)
        self.assertEqual(report["runtime"]["tokens"]["delta"], 6)
        self.assertEqual(report["runtime"]["cost"], dict(n=0, baseline=None, candidate=None,
                         delta=None, recorded=dict(baseline=1, candidate=1)))

    def test_missing_blank_and_ungraded_do_not_become_wins_or_zeroes(self):
        packet, key = bench.prepare(TASKS, BASE[:1], [dict(NEW[1], answer="  "), NEW[0]])
        self.assertEqual(packet["pairs"], [])
        result = bench.score(packet, key, ballot(packet))
        self.assertEqual(result["coverage"], dict(tasks=2, paired=0, graded=0, complete=False,
                         missing_answers=dict(baseline=["two"], candidate=["one"]), missing_grades=[]))
        self.assertIsNone(result["metrics"]["discovery"]["candidate"])
        self.assertEqual(sum(result["preferences"].values()), 0)
        with self.assertRaises(ValueError):
            bench.score(packet, key, ballot(packet, grade("one")))

    def test_invalid_tasks_and_submissions(self):
        for tasks, answers in [
            ([], []), (TASKS * 2, BASE), ([dict(TASKS[0], fixture=None)], []),
            ([dict(TASKS[0], query=" ")], []), (TASKS, BASE * 2), (TASKS, {}),
            (TASKS, [dict(BASE[0], id="outside")]), (TASKS, [dict(BASE[0], answer=3)]),
            (TASKS, [dict(BASE[0], model="leak")]),
        ]:
            with self.subTest(tasks=tasks, answers=answers), self.assertRaises(ValueError):
                bench.prepare(tasks, answers, [])
        for name, value in [("tokens", 1.5), ("tokens", True), ("cost", -1), ("cost", None),
                            ("elapsed_s", float("nan")), ("elapsed_s", float("inf"))]:
            with self.subTest(name=name, value=value), self.assertRaises(ValueError):
                bench.prepare(TASKS, BASE, [dict(NEW[0], **{name: value})])

    def test_edits_to_either_file_or_wrong_ballot_are_detected(self):
        grades = ballot(self.packet, grade("one"))
        packet = copy.deepcopy(self.packet)
        packet["pairs"][0]["A"] = "rewritten"
        key = copy.deepcopy(self.key)
        key["candidate_side"]["one"] = "A"
        with self.assertRaises(ValueError):
            bench.score(packet, self.key, grades)
        with self.assertRaises(ValueError):
            bench.score(self.packet, key, grades)
        with self.assertRaises(ValueError):
            bench.score(self.packet, self.key, dict(grades, packet_id="other"))

    def test_rejects_manipulated_ratings(self):
        row = grade("one")
        for rows in [[row, row], [grade("outside")], [grade("one", "candidate")],
                     [dict(row, reason="")], [dict(row, A={})], [dict(row, extra=True)],
                     [dict(row, B=dict(row["B"], bonus=4))]]:
            with self.subTest(rows=rows), self.assertRaises(ValueError):
                bench.score(self.packet, self.key, ballot(self.packet, *rows))
        for value in (True, 3.0, -1, 5, "2", None):
            row["A"]["evidence"] = value
            with self.subTest(value=value), self.assertRaises(ValueError):
                bench.score(self.packet, self.key, ballot(self.packet, row))

    def test_read_limits_encoded_bytes_including_bom(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "input"
            data = '"\u2603"'.encode("utf-8-sig")
            with patch.object(bench, "MAX_FILE_BYTES", len(data)):
                path.write_bytes(data)
                self.assertEqual(bench._read(path), "\u2603")
                path.write_bytes(data + b" ")
                with self.assertRaisesRegex(ValueError, "exceeds"):
                    bench._read(path)

    def test_depth_limit_and_parser_recursion_error(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "input"
            path.write_bytes(b'{"cost":1e-400}')
            with self.assertRaisesRegex(ValueError, "underflows"):
                bench._read(path)
            path.write_bytes(b"[[[[0]]]]")
            self.assertEqual(bench._read(path), [[[[0]]]])
            path.write_bytes(b"[[[[[0]]]]]")
            with self.assertRaisesRegex(ValueError, "nested too deeply"):
                bench._read(path)
            with patch.object(json, "loads", side_effect=RecursionError):
                with self.assertRaisesRegex(ValueError, "nested too deeply"):
                    bench._read(path)

    def test_partial_write_rolls_back_only_new_files(self):
        with tempfile.TemporaryDirectory() as folder:
            first, second = Path(folder) / "first", Path(folder) / "second"
            original_open = Path.open

            def partial_open(path, mode):
                stream = original_open(path, mode)
                if path == second:
                    write = stream.write

                    def partial_write(payload):
                        count = write(payload[:1])
                        if fail:
                            raise OSError("disk full")
                        return count

                    stream.write = partial_write
                return stream

            for fail in (True, False):
                with self.subTest(fail=fail), patch.object(Path, "open", partial_open):
                    with self.assertRaisesRegex(OSError, "disk full" if fail else "incomplete"):
                        bench._write_files((first, b"complete"), (second, b"partial"))
                    self.assertFalse(first.exists())
                    self.assertFalse(second.exists())

    def test_collision_preserves_existing_and_replaced_files(self):
        with tempfile.TemporaryDirectory() as folder:
            first, second = Path(folder) / "first", Path(folder) / "second"
            second.write_bytes(b"existing")
            with self.assertRaises(FileExistsError):
                bench._write_files((first, b"new"), (second, b"new"))
            self.assertFalse(first.exists())
            self.assertEqual(second.read_bytes(), b"existing")

            replacement = Path(folder) / "replacement"
            replacement.write_bytes(b"other writer")
            original_open = Path.open

            def replace_before_collision(path, mode):
                if path == second:
                    replacement.replace(first)
                return original_open(path, mode)

            with patch.object(Path, "open", replace_before_collision), self.assertRaises(FileExistsError):
                bench._write_files((first, b"new"), (second, b"new"))
            self.assertEqual(first.read_bytes(), b"other writer")
            self.assertEqual(second.read_bytes(), b"existing")

    def test_prepare_encodes_and_checks_both_outputs_before_creating_either(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            for name, rows in (("tasks", TASKS), ("base", BASE), ("new", NEW)):
                (root / name).write_text(json.dumps(rows), encoding="utf-8")
            args = ["prepare", "--tasks", str(root / "tasks"), "--baseline", str(root / "base"),
                    "--candidate", str(root / "new"), "--packet", str(root / "packet"),
                    "--key", str(root / "key")]
            errors = io.StringIO()
            with patch.object(bench, "_write_files") as write, patch.object(sys, "stderr", errors):
                with patch.object(bench, "MAX_FILE_BYTES", 200):
                    self.assertEqual(bench.main(args), 1)
                self.assertIn("bytes for scoring", errors.getvalue())
                (root / "base").write_text(json.dumps([dict(BASE[0], answer="\ud800")]), encoding="utf-8")
                self.assertEqual(bench.main(args), 1)
                write.assert_not_called()

    def test_cli_round_trip_and_file_safety(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)

            def run(*args, expected=0, error=None):
                process = subprocess.run([sys.executable, "-B", bench.__file__, *args],
                                         cwd=root, text=True, capture_output=True)
                self.assertEqual(process.returncode, expected, process.stderr)
                self.assertNotIn("Traceback", process.stderr)
                if error:
                    self.assertIn(error, process.stderr)
                return process.stdout

            for name, data in (("tasks", TASKS), ("base", BASE), ("new", NEW)):
                (root / name).write_text(json.dumps(data), encoding="utf-8-sig")
            inputs = ["prepare", "--tasks", "tasks", "--baseline", "base", "--candidate", "new"]
            prep = [*inputs, "--packet", "packet", "--key"]
            run(*prep, "./packet", expected=1)
            run(*prep, "base", expected=1)
            run(*prep, "missing/key", expected=1)
            self.assertFalse((root / "packet").exists())
            run(*inputs, "--packet", "missing/packet", "--key", "key", expected=1)
            self.assertFalse((root / "key").exists())
            run(*prep, "key")
            run(*prep, "key", expected=1)
            packet = json.loads((root / "packet").read_text(encoding="utf-8"))
            score = ["score", "--packet", "packet", "--key", "key", "--grades", "grades"]
            file = root / "grades"
            file.write_bytes(b"[" * 10000 + b"]" * 10000)
            run(*score, expected=1, error="nested too deeply")
            file.write_text(json.dumps(ballot(packet)).replace('"ratings":', '"ratings": [], "ratings":'),
                            encoding="utf-8")
            run(*score, expected=1)
            bad_grade = dict(grade("one"), reason="\ud800")
            file.write_text(json.dumps(ballot(packet, bad_grade)), encoding="utf-8")
            run(*score, "--out", "report", expected=1)
            self.assertFalse((root / "report").exists())
            file.write_text(json.dumps(ballot(packet, grade("one"))), encoding="utf-8")
            report = json.loads(run(*score))
            self.assertEqual(report["coverage"]["graded"], 1)
            key = json.loads((root / "key").read_text(encoding="utf-8"))
            self.assertEqual(report["results"][0]["candidate_side"], key["candidate_side"]["one"])
            run(*score, "--out", "report")
            run(*score, "--out", "report", expected=1)
            self.assertEqual(report, json.loads((root / "report").read_text(encoding="utf-8")))
