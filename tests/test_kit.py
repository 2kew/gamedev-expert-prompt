"""Verify the portable kit offline. Use python -m kit check --engine all for all runtimes."""

import json
from pathlib import Path
import runpy
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

import kit
from kit.check import check, verify
from kit.packs import PACKS
from kit.rules import catalog, parse


ROOT = Path(__file__).resolve().parents[1]


def cli(*args):
    return subprocess.run([sys.executable, "-m", "kit", *args], cwd=ROOT, capture_output=True, text=True)


def exported(rule_id, directory):
    entry = kit.show(rule_id, "custom")
    path = directory / entry["filename"]
    path.write_text(entry["code"], encoding="utf-8")
    return runpy.run_path(str(path))["sample"]


class CatalogTests(unittest.TestCase):
    def test_cached_catalog_is_read_only(self):
        for rules in (catalog(), catalog("systems")):
            with self.assertRaises(TypeError):
                rules["bartering"] = None
            self.assertEqual(rules["bartering"].id, "bartering")

    def test_coverage_and_structure(self):
        all_rules = list(catalog().values())
        self.assertEqual(set(kit.TARGETS), {"custom", "unity", "unreal", "godot", "threejs", "bevy"})
        self.assertEqual(len(all_rules), sum(len(catalog(key)) for key in PACKS))
        self.assertGreaterEqual(len(all_rules), 1000)
        self.assertEqual(len({rule.steps for rule in all_rules}), len(all_rules))
        files = set()
        for rule in all_rules:
            self.assertGreaterEqual(len(set(row[:-1] for row in rule.cases)), 3, rule.id)
            for engine in kit.TARGETS:
                with self.subTest(rule=rule.id, engine=engine):
                    entry = kit.show(rule.id, engine)
                    self.assertNotIn(entry["filename"], files)
                    files.add(entry["filename"])
                    for key in ("requires", "integration", "example", "tuning", "output", "inputs", "cases"):
                        self.assertTrue(entry[key])
                    self.assertIn(rule.output, entry["code"])
                    self.assertIn(rule.tuning, entry["code"])
                    self.assertTrue(all(len(case) == len(entry["inputs"]) + 1 for case in entry["cases"]))

    def test_search_and_preview(self):
        entry = kit.find("Field of view", limit=1)[0]
        self.assertEqual(entry["id"], "field-of-view")
        self.assertEqual(kit.find("camera damping")[0]["id"], "camera-damping")
        self.assertEqual(kit.find("unmatchedword"), [])
        with self.assertRaises(ValueError):
            kit.find("jump", 0)
        with self.assertRaises(ValueError):
            kit.show("../escape", "custom")
        with self.assertRaises(ValueError):
            kit.show("coyote-time", "unknown")
        result = cli("show", "jump-buffering", "--engine", "godot", "--json")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout), kit.show("jump-buffering", "godot"))

    def test_reject_invalid_expressions_and_duplicate_bodies(self):
        for value in ("x.foo", "__import__('os')", "x + missing", "x if x else 0", "max(x)",
                      "x > 0", "x = 2; x", "unused = x; x", "True", "1e999", "x[0]"):
            with self.subTest(value=value), self.assertRaises(ValueError):
                parse("demo", "test", "x", value, "A result", "A setting", [(1, 1), (2, 2)])
        first = ("demo", "one", "x", "x*2", "Double", "Try 3", [(1, 2), (2, 4)])
        alias = ("demo", "two", "power", "power * 2.0", "Twice", "Try 2", [(1, 2), (2, 4)])
        with patch.dict(PACKS, {"test": [first, alias]}), self.assertRaisesRegex(ValueError, "Identical"):
            catalog("test")

    def test_exclusive_export(self):
        with tempfile.TemporaryDirectory() as directory:
            args = ("export", "rain-washout", "--engine", "bevy", "--out", directory)
            result = cli(*args)
            self.assertEqual(result.returncode, 0, result.stderr)
            entry = kit.show("rain-washout", "bevy")
            path = Path(directory, entry["filename"])
            self.assertEqual(path.read_text(encoding="utf-8"), entry["code"])
            path.write_text("existing project edits", encoding="utf-8")
            self.assertNotEqual(cli(*args).returncode, 0)
            self.assertEqual(path.read_text(encoding="utf-8"), "existing project edits")


class ExecutionTests(unittest.TestCase):
    def test_tiny_positive_output_cannot_vanish(self):
        rule = parse("demo", "tiny", "x", "x", "Value", "Change x", [(1e-12, 1e-12), (1, 1)])
        with self.assertRaisesRegex(ValueError, "case/tiny/0"):
            verify([rule], "custom", "case/tiny/0 0\ncase/tiny/1 1")
        with tempfile.TemporaryDirectory() as directory:
            self.assertEqual(exported("drop-rate", Path(directory))(1e-320, .5), -1)

    def test_large_count_must_not_be_off_by_one(self):
        rule = parse("demo", "count", "x", "floor(x)", "Count", "Change x",
                     [(1, 1), (1000000, 1000000)])
        with self.assertRaisesRegex(ValueError, "case/count/1"):
            verify([rule], "custom", "case/count/0 1\ncase/count/1 1000001")

    def test_charge_carry_is_cleared_before_cast_at_capacity(self):
        with tempfile.TemporaryDirectory() as directory:
            charges = exported("ability-charges", Path(directory))
            available = charges(0, 3, 9, 5, 0)
            self.assertEqual(available, 1)
            # Four seconds left over, plus one new second.
            available = charges(available, 3, 4 + 1, 5, 0)
            self.assertEqual(available, 2)
            # Reaching full discards the extra four seconds even with a cast.
            available = charges(available, 3, 9, 5, 1)
            self.assertEqual(available, 2)
            self.assertEqual(charges(available, 3, 1, 5, 0), 2)

    def test_all_python_ports(self):
        rules = list(catalog().values())
        self.assertEqual(check(rules, "custom"), sum(len(rule.cases) for rule in rules))

    def test_runner_rejects_partial_or_wrong_results(self):
        rule = catalog()["camera-damping"]
        labels = [f"case/{rule.id}/{i}" for i in range(len(rule.cases))]
        for lines in ([], [f"{label} 999" for label in labels], [f"{label} nan" for label in labels]):
            with self.assertRaises(ValueError):
                verify([rule], "custom", "\n".join(lines))

    def test_scent_in_rain_and_switching_to_bait(self):
        with tempfile.TemporaryDirectory() as directory:
            sample = {name: exported(name, Path(directory)) for name in catalog("survival")}
            self.assertEqual(sample["scent-trail"](.4, 1.7, 1, 0), 2)
            wet, dry = [sample["rain-washout"](1, .1, .7, 1, cover, 1) for cover in (0, 1)]
            exposed, sheltered = [sample["scent-memory"](0, scent, 0, 3, .25, .2, 1)
                                  for scent in (wet, dry)]
            self.assertEqual(exposed, 0)
            self.assertAlmostEqual(sheltered, .9)
            goal = sample["lure-selection"](sheltered, 1, 1, 1, 1, 1, .1)
            self.assertEqual(goal, 1)
            goal = sample["lure-selection"](sheltered, 3, 1, 1, 1, goal, .1)
            self.assertEqual(goal, 2)
            self.assertEqual(sample["investigation"](goal, 1, 0, 0, 0, 5), 1)
            self.assertEqual(sample["investigation"](goal, 0, 0, 0, 1, 5), -1)
            self.assertEqual(sample["lure-selection"](sheltered, 3, 1, 1, 0, goal, .1), 1)

    def test_frame_subdivision_and_ledge_grace(self):
        with tempfile.TemporaryDirectory() as directory:
            damping = exported("camera-damping", Path(directory))
            grace = exported("coyote-time", Path(directory))
            self.assertAlmostEqual(damping(0, 7, .1, .2), damping(damping(0, 7, .1, .1), 7, .1, .1))
            remaining = grace(1, 0, 0, .12, .02)
            remaining = grace(0, 0, remaining, .12, .02)
            self.assertAlmostEqual(remaining, .1)
            self.assertEqual(grace(0, 1, remaining, .12, .02), 0)
            self.assertEqual(grace(0, 0, remaining, .12, .12), 0)


if __name__ == "__main__":
    unittest.main()
