"""Standalone bundle coverage. Native release checks also exercise compiled targets."""

import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from kit import TARGETS, show
from kit.bundle import preview
from kit.rules import catalog


ROOT = Path(__file__).resolve().parents[1]
IDS = ["camera-damping", "coyote-time"]


def cli(*args):
    return subprocess.run([sys.executable, "-m", "kit", "bundle", *args],
                          cwd=ROOT, capture_output=True, text=True)


class BundleTests(unittest.TestCase):
    def test_all_sources_and_cases(self):
        ids = list(catalog())
        count = sum(len(rule.cases) for rule in catalog().values())
        for engine in TARGETS:
            with self.subTest(engine=engine):
                plan = preview(ids, engine)
                self.assertEqual(plan["rule_ids"], ids)
                self.assertEqual(plan["case_count"], count)
                files = plan["files"]
                test, = (files[key] for key in files if key.startswith("check.") and key != "check.csproj")
                self.assertEqual(test.count("case/"), count)
                self.assertIn(plan["test_command"], files["README.md"])
                for key in files:
                    self.assertEqual(Path(key).name, key)
                for key in ids:
                    entry = show(key, engine)
                    self.assertEqual(files[entry["filename"]], entry["code"])

    def test_guide_and_preview_are_self_contained(self):
        hooks = dict(unity="FixedUpdate", godot="_physics_process", unreal="BeginPlay",
                     bevy="FixedUpdate", threejs="setAnimationLoop", custom="fixed tick")
        for engine, hook in hooks.items():
            with self.subTest(engine=engine), patch("subprocess.run", side_effect=AssertionError), \
                    patch("pathlib.Path.open", side_effect=AssertionError):
                plan = preview(IDS, engine)
                self.assertEqual(json.loads(json.dumps(plan)), preview(tuple(IDS), engine))
                guide = plan["files"]["README.md"]
                self.assertIn(hook, guide)
                self.assertIn("seconds", guide)
                for key in IDS:
                    entry = show(key, engine)
                    for field in ("requires", "output", "tuning", "example", "filename"):
                        self.assertIn(entry[field], guide)
                    for name in entry["inputs"]:
                        self.assertIn(name + "=", guide)

    def test_reject_invalid_requests(self):
        for ids in ([], None, "camera-damping", [None], [[]], IDS * 2, ["../file"]):
            with self.subTest(ids=ids), self.assertRaises(ValueError):
                preview(ids, "unity")
        with self.assertRaises(ValueError):
            preview(IDS, "unknown")

    def test_cli_preview_and_exclusive_destination(self):
        args = (*IDS, "--engine", "custom")
        with tempfile.TemporaryDirectory() as directory:
            dest = Path(directory, "nested", "bundle")
            for invalid in [args, (*args, "--json", "--out", dest), (IDS[0], *args, "--out", dest),
                            ("unknown", *args, "--out", dest)]:
                self.assertNotEqual(cli(*invalid).returncode, 0)
                self.assertFalse(dest.exists())
            result = cli(*args, "--json")
            self.assertEqual(result.returncode, 0, result.stderr)
            plan = json.loads(result.stdout)
            self.assertEqual(plan, preview(IDS, "custom"))
            result = cli(*args, "--out", dest)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual({p.name: p.read_bytes() for p in dest.iterdir()},
                             {k: v.encode() for k, v in plan["files"].items()})
            guide = dest / "README.md"
            guide.write_text("edits")
            self.assertNotEqual(cli(*args, "--out", dest).returncode, 0)
            self.assertEqual(guide.read_text(), "edits")

    def run_bundle(self, engine, command, broken):
        with tempfile.TemporaryDirectory() as directory:
            plan = preview(list(catalog()), engine)
            for name, content in plan["files"].items():
                Path(directory, name).write_text(content, encoding="utf-8")

            def run():
                return subprocess.run(command, cwd=directory, capture_output=True, text=True, timeout=60)

            result = run()
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn(f"Passed {plan['case_count']} cases", result.stdout)
            Path(directory, show(IDS[0], engine)["filename"]).write_text(broken, encoding="utf-8")
            result = run()
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("case/camera-damping/0", result.stderr)

    def test_python(self):
        self.run_bundle("custom", [sys.executable, "-E", "-S", "-B", "check.py"],
                        "def sample(*args): return float('nan')\n")

    @unittest.skipUnless(shutil.which("node"), "Node.js is unavailable")
    def test_javascript(self):
        self.run_bundle("threejs", ["node", "check.mjs"],
                        "export function gdt_camera_damping() { return NaN; }\n")


if __name__ == "__main__":
    unittest.main()
