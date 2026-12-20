"""Synthetic recordings and offline CLI checks for the telemetry analyzer."""
from contextlib import redirect_stderr, redirect_stdout
from io import BytesIO, StringIO
import json
import math
from pathlib import Path
import re
import stat
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import diagnostics as d


def trace(*rows, **options):
    return dict(trials=list(rows), **options)


def single(**measurements):
    return trace(dict(id="a", **measurements))


def run_cli(*blobs, flags=()):
    out, err = StringIO(), StringIO()
    # Keep the real regular-file check. Substitute only the bytes read from disk.
    with patch.object(Path, "open", side_effect=[BytesIO(data) for data in blobs]), \
            redirect_stdout(out), redirect_stderr(err):
        status = d.main([*([__file__] * len(blobs)), *flags])
    return status, out.getvalue(), err.getvalue()


class Measurements(unittest.TestCase):
    def test_intervals_first_and_last_clock_are_independent(self):
        data = single(input_ms=100, start_ms=109, hitbox_on_ms=150, contact_ms=162,
                      hitbox_off_ms=177, feedback_ms=162, reaction_ms=185,
                      hitstop_start_ms=164, hitstop_end_ms=190)
        untouched = json.dumps(data)
        result = d.analyze(data)
        self.assertEqual({k: v["median"] for k, v in result["metrics"].items()}, {
            "button_to_start_ms": 9, "startup_ms": 41, "hitbox_active_ms": 27,
            "hitbox_to_contact_ms": 12, "button_to_contact_ms": 62,
            "feedback_delay_ms": 0, "reaction_delay_ms": 23, "hitstop_ms": 26,
        })
        self.assertEqual(json.dumps(data), untouched)
        self.assertIsNone(result["frames"]["median"])
        self.assertIsNone(result["frames"]["over_budget"])
        json.dumps(result, allow_nan=False)

    def test_missing_timestamps_are_not_misses_or_zero_duration(self):
        data = trace(dict(id="whiff", input_ms=0, start_ms=1),
                     dict(id="late", input_ms=2, missed=True),
                     dict(id="partial", input_ms=3),
                     dict(id="consumed", input_ms=5, missed=False),
                     dict(id="impact", contact_ms=0, feedback_ms=7))
        report = d.analyze(data)
        inputs = report["inputs"]
        self.assertEqual((inputs["known"], inputs["missed"], inputs["unknown"]), (3, 1, 1))
        self.assertAlmostEqual(inputs["missed_pct"], 100 / 3)
        self.assertEqual(report["metrics"]["button_to_start_ms"]["n"], 1)
        self.assertEqual(report["metrics"]["feedback_delay_ms"]["min"], 7)
        self.assertIsNone(report["metrics"]["startup_ms"]["median"])
        self.assertIsNone(d.analyze(single(input_ms=1))["inputs"]["missed_pct"])

    def test_pacing_nearest_rank_and_target_override(self):
        data = single(frames_ms=list(range(20, 0, -1)))
        self.assertIsNone(d.analyze(data)["frames"]["over_budget"])
        data["fps"] = 50
        self.assertEqual(d.analyze(data)["frames"]["over_budget"], 0)
        report = d.analyze(data, fps=100)
        self.assertEqual(report["frames"], dict(n=20, min=1, median=10.5, p95=19, max=20,
                         budget_ms=10, over_budget=10, over_budget_pct=50))
        self.assertIn("10/20", report["findings"][0])
        self.assertIn("override", " ".join(report["caveats"]))

    def test_ordering_across_gaps_drops_attack_but_keeps_frames(self):
        rows = [
            dict(input_ms=5, start_ms=3),
            dict(start_ms=6, hitbox_on_ms=5),
            dict(hitbox_on_ms=10, contact_ms=9),
            dict(contact_ms=15, hitbox_off_ms=14),
            dict(input_ms=32, hitbox_off_ms=1),
            dict(contact_ms=1, reaction_ms=0),
            dict(contact_ms=1, feedback_ms=0),
            dict(contact_ms=1, hitstop_end_ms=0),
            dict(hitstop_start_ms=3, hitstop_end_ms=1),
        ]
        for row in rows:
            with self.subTest(row=row):
                report = d.analyze(single(**row, frames_ms=[20]))
                self.assertEqual(report["invalid_attacks"], 1)
                self.assertIn("precedes", report["findings"][0])
                self.assertEqual(report["inputs"]["presses"], 0)
                self.assertEqual(report["frames"]["n"], 1)
                self.assertFalse(any(v["n"] for v in report["metrics"].values()))


class Experiments(unittest.TestCase):
    def test_even_decimal_frame_medians_and_real_changes(self):
        def frames(sample):
            return trace(*(dict(id=str(i), frames_ms=sample) for i in range(50)))
        a = frames([15, 16.1, 16.3, 17])
        same = d.compare(a, frames([15, 16.2, 16.2, 17]))
        self.assertEqual(same["paired"]["frame_median_ms"]["unchanged"], 50)
        self.assertFalse(same["findings"])
        slower = d.compare(a, frames([15, 16.2, 16.4, 17]))
        self.assertEqual(slower["paired"]["frame_median_ms"]["higher"], 50)
        self.assertEqual(slower["paired"]["frame_median_ms"]["median"], 0.1)

    def test_fractional_durations_ignore_clock_origin(self):
        before = single(input_ms=0.1, start_ms=0.3)
        for start, end in ((100.1, 100.3), (100_000_000_000_000.1, 100_000_000_000_000.3)):
            with self.subTest(start=start):
                result = d.compare(before, single(input_ms=start, start_ms=end))
                for side in ("baseline", "variant"):
                    self.assertEqual(result[side]["metrics"]["button_to_start_ms"]["median"], 0.2)
                change = result["paired"]["button_to_start_ms"]
                self.assertEqual((change["median"], change["unchanged"]), (0, 1))
                self.assertEqual((change["lower"], change["higher"]), (0, 0))
                self.assertEqual(result["findings"], [])
                json.dumps(result, allow_nan=False)

        # A real small change must still be counted.
        after = single(input_ms=100.1, start_ms=100.30000001)
        self.assertEqual(d.compare(before, after)["paired"]["button_to_start_ms"]["higher"], 1)

    def test_pair_by_id_before_aggregating(self):
        def run(times):
            return trace(*(dict(id=key, input_ms=0, start_ms=t) for key, t in times))

        before = run([("a", 1), ("b", 3), ("c", 100), ("absent", 999)])
        after = run([("c", 101), ("a", 11), ("b", 2), ("extra", 0)])
        result = d.compare(before, after)
        self.assertEqual(result["matched_trials"], 3)
        self.assertEqual(result["baseline_only"], 1)
        self.assertEqual(result["variant_only"], 1)
        delta = result["paired"]["button_to_start_ms"]
        self.assertEqual((delta["median"], delta["n"], delta["lower"], delta["higher"]), (1, 3, 1, 2))
        self.assertEqual(delta["unit"], "ms")

    def test_frames_equal_window_weight(self):
        a = trace(dict(id="a", frames_ms=[10] * 100), dict(id="b", frames_ms=[20]))
        b = trace(dict(id="a", frames_ms=[11]), dict(id="b", frames_ms=[5]))
        result = d.compare(a, b, fps=100)
        self.assertEqual(result["paired"]["over_budget_pct"]["mean"], 0)
        self.assertEqual(result["paired"]["frame_p95_ms"]["median"], -7)
        self.assertEqual(result["paired"]["frame_median_ms"]["n"], 2)

    def test_unusable_pairs_and_conditions(self):
        a = single(input_ms=1, start_ms=2)
        for b in (single(input_ms=0), trace(dict(id="b", frames_ms=[20]))):
            result = d.compare(a, b)
            self.assertEqual(result["paired"], {})
            self.assertIn("No comparable", " ".join(result["caveats"]))
        with self.assertRaisesRegex(ValueError, "scenario"):
            d.compare(a, dict(a, scenario="alternate"))
        with self.assertRaisesRegex(ValueError, "fps"):
            d.compare(dict(a, fps=60), dict(a, fps=90))
        self.assertEqual(d.compare(dict(a, fps=60), a, fps=30)["baseline"]["fps"], 30)

    def test_all_starts_lost_but_outcomes_still_paired(self):
        result = d.compare(single(input_ms=0, start_ms=10), single(input_ms=0, missed=True))
        self.assertEqual(result["paired"]["missed_pct"]["mean"], 100)
        self.assertNotIn("button_to_start_ms", result["paired"])
        self.assertIn("No usable pairs for button_to_start_ms", " ".join(result["caveats"]))


class InputValidation(unittest.TestCase):
    def test_decimal_limit_checked_before_float_rounding(self):
        status, out, err = run_cli(b'{"trials":[{"id":"a","input_ms":9007199254740993.0}]}')
        self.assertEqual((status, out), (1, ""))
        self.assertIn("2^53", err)

    def test_json_underflow_distinguishes_nonzero_from_zero(self):
        for token in (b"1e-400", b"-1e-400", b"-0.01E-9999"):
            with self.subTest(token=token):
                status, out, err = run_cli(b'{"trials":[{"id":"a","input_ms":' + token + b'}]}')
                self.assertEqual((status, out), (1, ""))
                self.assertIn("underflow", err)
        with patch.object(Path, "open", return_value=BytesIO(b"[0e-400,-0.000E+999,5e-324]")):
            self.assertEqual(d.load(__file__), [0, 0, 5e-324])

    def test_load_only_decodes_and_unknown_keys_stay_private(self):
        for data in (dict(single(input_ms=0), secret_key=0), single(input_ms=0, secret_key=0)):
            blob = json.dumps(data).encode()
            with patch.object(Path, "open", return_value=BytesIO(blob)):
                self.assertEqual(d.load(__file__), data)
            with self.assertRaises(ValueError):
                d.analyze(data)
            with self.assertRaises(ValueError):
                d.compare(single(input_ms=0), data)
            status, out, err = run_cli(blob, flags=["--json"])
            self.assertEqual((status, out), (1, ""))
            self.assertIn("unknown field", err)
            self.assertNotIn("secret_key", err)

    def test_unc_rejected_before_filesystem_access(self):
        for path in (r"\\server\share\trace.json", "//server/share/trace.json"):
            with self.subTest(path=path), patch.object(Path, "lstat") as probe, \
                    patch.object(Path, "open") as read:
                with self.assertRaises(ValueError):
                    d.load(path)
                probe.assert_not_called()
                read.assert_not_called()

    def test_reparse_points_rejected_before_descent_or_normalization(self):
        base = Path(__file__).absolute().parent
        original = Path.lstat

        def checked(path):
            if path == base / "junction":
                return SimpleNamespace(st_mode=stat.S_IFDIR, st_file_attributes=stat.FILE_ATTRIBUTE_REPARSE_POINT)
            if path == base / "file":
                return SimpleNamespace(st_mode=stat.S_IFREG, st_file_attributes=stat.FILE_ATTRIBUTE_REPARSE_POINT)
            if base in path.parents:
                self.fail("probed beyond a reparse point")
            return original(path)

        for path in ("junction/trace.json", "junction/../trace.json", "file"):
            with self.subTest(path=path), patch.object(Path, "lstat", checked), \
                    patch.object(Path, "open") as read:
                with self.assertRaisesRegex(ValueError, "reparse"):
                    d.load(base / path)
                read.assert_not_called()

    def test_symlinks_rejected_including_before_parent_step(self):
        with TemporaryDirectory() as folder:
            root = Path(folder).resolve()
            (root / "real").mkdir()
            (root / "trace.json").write_bytes(b"{}")
            try:
                (root / "link").symlink_to(root / "real", target_is_directory=True)
                (root / "file").symlink_to(root / "trace.json")
            except OSError as error:
                self.skipTest(str(error))
            self.assertEqual(d.load(root / "real" / ".." / "trace.json"), {})
            with patch.object(Path, "open") as read:
                for path in ("file", "link/../trace.json", "link/trace.json"):
                    with self.subTest(path=path), self.assertRaisesRegex(ValueError, "link"):
                        d.load(root / path)
                read.assert_not_called()

    def test_schema(self):
        for data in (None, [], {}, trace(), {"trials": 0}, trace(None), trace({}),
                     trace(dict(input_ms=0)), trace(dict(id="", input_ms=0)),
                     trace(dict(id=1, input_ms=0)), trace(dict(id="\ud800", input_ms=0)),
                     trace(dict(id="a", start_ms=1), dict(id="a", start_ms=2)),
                     single(), single(frames_ms=[]), single(frames_ms="16"),
                     single(frames_ms=[0]), single(frames_ms=[False]), single(start=1),
                     single(input_ms=0, missed=1), single(start_ms=3, missed=False),
                     single(input_ms=0, start_ms=1, missed=True),
                     dict(single(input_ms=0), fps=None), dict(single(input_ms=0), scenario=[])):
            with self.subTest(data=data), self.assertRaises(ValueError):
                d.analyze(data)

    def test_bad_numbers_and_counts(self):
        for n in (math.inf, -math.inf, math.nan, True, "1", -1, 10**500):
            with self.subTest(n=n), self.assertRaises(ValueError):
                d.analyze(single(input_ms=n))
            with self.assertRaises(ValueError):
                d.analyze(single(frames_ms=[n]))
            with self.assertRaises(ValueError):
                d.analyze(single(input_ms=0), fps=n)
        for n in (0, 5e-324):
            with self.assertRaises(ValueError):
                d.analyze(single(input_ms=0), fps=n)
        with patch.object(d, "MAX_TRIALS", 1), self.assertRaises(ValueError):
            d.analyze(trace(dict(id="a", input_ms=0), dict(id="b", input_ms=2)))
        with patch.object(d, "MAX_FRAMES", 1), self.assertRaises(ValueError):
            d.analyze(trace(dict(id="a", frames_ms=[1]), dict(id="b", frames_ms=[2])))

    def test_cli_invalid_input(self):
        for invalid in (b"invalid", b"\xff", b"[" * 5000, b'{"trials":[],"trials":[]}',
                        b'{"fps":' + b'1' * 5000 + b'}',
                        b'{"trials":[{"id":"a","input_ms":NaN}]}',
                        b'{"trials":[{"id":"a","start_ms":1e400}]}'):
            status, out, err = run_cli(invalid, flags=["--json"])
            self.assertEqual((status, out), (1, ""))
            self.assertIn("diagnostics:", err)
            self.assertNotIn("Traceback", err)
        with patch.object(d, "MAX_BYTES", 4):
            self.assertIn("exceeds", run_cli(b"{}   ")[2])
        with self.assertRaises(ValueError):
            d.load(Path(__file__).parent)
        with TemporaryDirectory() as folder, self.assertRaisesRegex(ValueError, "regular local"):
            d.load(Path(folder).resolve() / "missing.json")

    def test_documented_sample_both_output_formats(self):
        doc = Path(__file__).resolve().parents[1] / "docs" / "diagnostics.md"
        a, b = (s.encode() for s in re.findall(r"```json\n(.*?)\n```", doc.read_text("utf-8"), re.S))
        self.assertIn("startup_ms: n=1, median=40", run_cli(a)[1])
        self.assertIn("Matched trials: 2", run_cli(a, b)[1])
        status, out, err = run_cli(a, b, flags=["--fps", "60", "--json"])
        self.assertEqual((status, err), (0, ""))
        paired = json.loads(out)["paired"]
        self.assertEqual(paired["button_to_start_ms"]["median"], -10)
        self.assertEqual(paired["button_to_start_ms"]["n"], 1)
        self.assertEqual(paired["missed_pct"]["mean"], 50)
        self.assertEqual(paired["over_budget_pct"]["mean"], 25)


if __name__ == "__main__":
    unittest.main()
