import copy
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import mentor_benchmark as bench


def runs():
    return {arm: [dict(id=task, first=f"reply {n} {task}", followup=f"update {n}")
                  for task in reversed(bench.tasks())] for n, arm in enumerate(bench.ARMS)}


def ballot(packet):
    grades = []
    for row in packet["tasks"]:
        for label, answer in row["answers"].items():
            if all(v.strip() for v in answer.values()):
                grades.append(dict(id=row["id"], label=label, reason="Concrete example",
                                   **dict.fromkeys(bench.METRICS, 1)))
    return dict(packet_id=packet["packet_id"], ratings=grades)


class MentorTests(unittest.TestCase):
    def setUp(self):
        self.runs = runs()
        self.packet, self.key = bench.prepare(self.runs)
        self.grades = ballot(self.packet)

    def test_mask_by_task_and_preserve_turns(self):
        self.assertEqual(list(bench.tasks()), ["reticle", "radio", "focus", "atlas", "platform", "relay"])
        with patch.object(bench.secrets.SystemRandom, "shuffle", side_effect=lambda a: a.reverse()) as shuffle:
            packet, key = bench.prepare(self.runs)
        self.assertEqual(shuffle.call_count, 6)
        self.assertNotEqual(self.packet["packet_id"], packet["packet_id"])
        self.assertEqual(set(packet), {"packet_id", "tasks"})
        for row in packet["tasks"]:
            self.assertEqual(set(row), {"id", "first", "followup", "checks", "answers"})
            self.assertEqual(list(row["answers"]), list("ABCD"))
            self.assertEqual(key["sides"][row["id"]]["A"], "combined")
            self.assertEqual(row["answers"]["A"], dict(first=f"reply 3 {row['id']}", followup="update 3"))

    def test_unblind_ties_and_paired_means(self):
        row = self.grades["ratings"][0]
        arm = self.key["sides"][row["id"]][row["label"]]
        row["teaching"] = 2
        self.grades["ratings"].reverse()
        report = bench.score(self.packet, self.key, self.grades)
        self.assertEqual(report["paired"], 6)
        self.assertEqual(report["ties"], 5)
        self.assertEqual(report["wins"][arm], 1)
        self.assertEqual(report["results"][0]["leaders"], [arm])
        self.assertEqual(report["results"][0]["grades"][arm]["total"], 8)
        self.assertEqual(report["means"][arm]["total"], 43 / 6)

    def test_failures_exclude_only_affected_tasks(self):
        self.runs["plain"].pop()
        self.runs["catalog"][0]["followup"] = "  "
        packet, key = bench.prepare(self.runs)
        report = bench.score(packet, key, ballot(packet))
        self.assertEqual(report["failures"]["plain"], ["reticle"])
        self.assertEqual(report["failures"]["catalog"], ["relay"])
        self.assertEqual(report["paired"], 4)
        self.assertEqual(report["ties"], 4)
        self.assertEqual(report["results"][0]["leaders"], [])
        self.assertEqual(len(report["results"][0]["grades"]), 3)
        packet, key = bench.prepare(dict.fromkeys(bench.ARMS, []))
        report = bench.score(packet, key, ballot(packet))
        self.assertEqual(report["paired"], 0)
        self.assertIsNone(report["means"]["skill"]["total"])
        with self.assertRaises(ValueError):
            bench.score(packet, key, dict(self.grades, packet_id=packet["packet_id"]))

    def test_reject_malformed_runs_and_ratings(self):
        row = self.runs["plain"][0]
        for rows in [[row, row], [dict(row, id="new")], [dict(row, model="leak")],
                     [dict(row, first=True)], [dict(row, followup=None)]]:
            with self.assertRaises(ValueError):
                bench.prepare(dict(self.runs, plain=rows))
        grades = self.grades["ratings"]
        bad = [grades[1:], grades + grades[:1]]
        for change in (dict(label="E"), dict(reason=" "), dict(extra=2), dict(id="unknown"),
                       *(dict(precision=v) for v in [True, None, -1, 3, 1.0, "2"])):
            bad.append([dict(grades[0], **change), *grades[1:]])
        for rows in bad:
            with self.assertRaises(ValueError):
                bench.score(self.packet, self.key, dict(self.grades, ratings=rows))

    def test_mismatched_packet_key_and_ballot(self):
        packet = copy.deepcopy(self.packet)
        packet["tasks"][0]["answers"]["A"]["first"] += " changed"
        for p, k, g in [(packet, self.key, self.grades),
                        (self.packet, dict(self.key, nonce="different"), self.grades),
                        (self.packet, self.key, dict(self.grades, packet_id="different"))]:
            with self.assertRaises(ValueError):
                bench.score(p, k, g)

    def test_cli_roundtrip_and_fresh_outputs(self):
        with tempfile.TemporaryDirectory() as folder, patch("sys.stderr", new=io.StringIO()):
            root = Path(folder)
            for arm, rows in self.runs.items():
                (root / f"{arm}.json").write_text(json.dumps(rows), encoding="utf-8")
            packet, key, grades, report = (root / name for name in ("packet", "key", "grades", "report"))
            paths = ["--packet", str(packet), "--key", str(key)]
            prepare = ["prepare", "--runs", folder, *paths]
            score = ["score", "--grades", str(grades), "--report", str(report), *paths]
            self.assertEqual(bench.main(prepare), 0)
            original = packet.read_bytes()
            self.assertEqual(bench.main([*prepare, "--key", str(root / "other")]), 1)
            self.assertEqual(original, packet.read_bytes())
            self.assertFalse((root / "other").exists())
            grades.write_text(json.dumps(ballot(json.loads(original))), encoding="utf-8")
            self.assertEqual(bench.main(score), 0)
            self.assertEqual(json.loads(report.read_bytes())["ties"], 6)
            self.assertEqual(bench.main(score), 1)

    def test_packet_input_limits(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "packet"
            for invalid in (b'{"x":1,"x":2}', b"[[[[[[]]]]]]", b"\xff"):
                path.write_bytes(invalid)
                with self.assertRaises(ValueError):
                    bench._packet(path)
            path.write_bytes(b"{}")
            with patch.object(bench.io, "MAX_FILE_BYTES", 1), self.assertRaises(ValueError):
                bench._packet(path)
