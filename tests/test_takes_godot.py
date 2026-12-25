"""Run the Takes runtime for Godot inside real headless games. Needs GODOT_EXE, and Node for the tool test."""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
GODOT = os.environ.get("GODOT_EXE")
NODE = shutil.which("node")
# Expected in the output of the suites that provoke it. Anything else Godot reports is a failure.
NOISE = ("SCRIPT ERROR", "ERROR:", "WARNING:")


@unittest.skipUnless(GODOT, "GODOT_EXE is not set")
class GodotRuntimeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # A folder outside the repository would do. This one is easy to look at after a failure.
        base = ROOT / ".local" / "takes-godot"
        base.mkdir(parents=True, exist_ok=True)
        cls.box = Path(tempfile.mkdtemp(prefix="run-", dir=base))
        cls.addClassCleanup(shutil.rmtree, cls.box, ignore_errors=True)
        # A script that does not compile would make every suite below run into its timeouts.
        cls.compiled = cls.suite("compile")[0]
        if "RESULT 1 passed, 0 failed" not in cls.compiled.stdout:
            raise AssertionError(cls.compiled.stdout + cls.compiled.stderr)
        jobs = {"cases": cls.suite, "bound": cls.suite, "rounds": cls.suite, "answers": cls.suite, "errors": cls.suite, "running": cls.suite,
                "keys": cls.suite, "pointer": cls.suite, "words": cls.suite, "typing": cls.suite,
                "values": cls.suite, "several": cls.suite, "seconds": cls.suite, "blind": cls.suite, "level": cls.suite, "glow": cls.suite,
                "boost": cls.suite, "replay": cls.suite, "swap": cls.suite, "crowd": cls.suite, "overwritten": cls.suite, "shared": cls.suite, "pausing": cls.suite, "spawn": cls.suite, "gone": cls.suite,
                "narrow": cls.suite, "place": cls.place, "held": cls.twice, "newer": cls.twice,
                "inactive": cls.inactive, "restart": cls.restart, "tool": cls.tool, "editor": cls.editor}
        with ThreadPoolExecutor(5) as pool:
            cls.results = {name: pool.submit(cls.timed, name, run) for name, run in jobs.items()}

    @staticmethod
    def timed(name, run):
        start = time.monotonic()
        try:
            return run(name)
        finally:
            if "-v" in sys.argv:
                print(f"{name}: {time.monotonic() - start:.1f} s", file=sys.stderr)

    @classmethod
    def project(cls, name):
        folder = cls.box / name
        shutil.copytree(ROOT / "tests" / "takes_godot", folder)
        shutil.copytree(ROOT / "skills" / "takes" / "godot", folder / "addons" / "takes")
        return folder

    @staticmethod
    def command(folder, *args):
        return [GODOT, "--headless", "--path", str(folder), *args]

    @classmethod
    def play(cls, folder, suite, **env):
        # Without its script nothing would end the compile check.
        stop = ["--quit-after", "300"] if suite == "compile" else []
        return subprocess.run(cls.command(folder, *stop, "--", suite, str(ROOT / "skills" / "takes" / "cases.json")), capture_output=True,
                              text=True, encoding="utf-8", errors="replace", timeout=40, env={**os.environ, **env})

    @classmethod
    def suite(cls, name):
        return [cls.play(cls.project(name), name)]

    @classmethod
    def inactive(cls, name):
        return [cls.play(cls.project(name), name, TAKES_GAME=str(cls.box / "missing"))]

    @classmethod
    def restart(cls, name):
        folder = cls.project(name)
        first = cls.play(folder, "first")
        cls.left_behind = json.loads((folder / ".takes" / "live.json").read_text(encoding="utf-8"))
        second = cls.play(folder, "second")
        path = folder / ".takes" / "round.json"
        new = {**json.loads(path.read_text(encoding="utf-8")), "id": "r2", "from": "r1", "base": {"freeze": 70, "trail": True}}
        path.write_text(json.dumps(new), encoding="utf-8")
        return [first, second, cls.play(folder, "third")]

    @classmethod
    def twice(cls, name):
        folder = cls.project(name)
        return [cls.play(folder, name), cls.play(folder, name + "_again")]

    @classmethod
    def place(cls, name):
        folder = cls.project(name)
        return [cls.play(folder, name + step) for step in ("", "_menu", "_back")]

    @classmethod
    def tool(cls, name):
        if not NODE:
            return None
        folder = cls.project(name)

        def takes(*args, text=None):
            done = subprocess.run([NODE, str(ROOT / "skills" / "takes" / "takes.mjs"), *args, "--game", str(folder), "--json"], input=text,
                                  capture_output=True, text=True, encoding="utf-8", timeout=30)
            return done.returncode, done.stdout + done.stderr

        parts = [{"id": "freeze", "name": "Freeze", "dials": ["hitstop_ms"]}, {"id": "trail", "name": "Trail", "dials": ["trail"]}]
        first = {"parts": parts, "takes": [{"id": "heavy", "name": "Heavy", "set": {"hitstop_ms": 110, "trail": True}}]}
        second = {"parts": parts, "takes": [{"id": "plain", "name": "Plain", "set": {"trail": False}}]}
        # The console build of Godot blocks on a pipe nobody reads yet, so its output goes to a file.
        log = folder / "output.txt"
        with log.open("wb") as output, subprocess.Popen(cls.command(folder, "--", "tool"), stdout=output, stderr=output) as game:
            live = folder / ".takes" / "live.json"
            end = time.monotonic() + 8
            while time.monotonic() < end:
                time.sleep(0.05)
                try:
                    if "hitstop_ms" in live.read_text(encoding="utf-8"):
                        break
                except OSError:
                    pass  # Not there yet, or being replaced.
            steps = {"status": takes("status"), "push": takes("push", "-", text=json.dumps(first)),
                     "wait": takes("wait", "--timeout", "6")}
            time.sleep(0.5)  # Long enough for the game to see that the answer was read.
            steps["again"] = takes("push", "-", text=json.dumps(second))
            game.wait(timeout=30)
        steps["game"] = (game.returncode, log.read_text(encoding="utf-8", errors="replace"))
        steps["clean"] = takes("clean")
        return steps

    @classmethod
    def editor(cls, name):
        folder = cls.project(name)
        (folder / ".takes").mkdir()
        icon = '<svg xmlns="http://www.w3.org/2000/svg" width="8" height="8"/>'
        for place in (folder, folder / ".takes"):
            (place / "icon.svg").write_text(icon, encoding="utf-8")
        done = subprocess.run(cls.command(folder, "--import"), capture_output=True, text=True, encoding="utf-8",
                              errors="replace", timeout=60)
        return folder, done

    def passes(self, name, quiet=True):
        for done in self.results[name].result():
            output = done.stdout + done.stderr
            self.assertIn(" passed, 0 failed", output, output)
            self.assertEqual(0, done.returncode, output)
            self.assertNotIn("SCRIPT ERROR", output) # It ends a suite early, without a failed check.
            if quiet:
                self.assertFalse([line for line in output.splitlines() if line.startswith(NOISE)], output)

    def test_shared_cases(self):
        self.passes("cases")

    def test_bound_properties(self):
        self.passes("bound")

    def test_rounds(self):
        self.passes("rounds")

    def test_a_round_reaches_a_running_game(self):
        self.passes("running")

    def test_answers(self):
        self.passes("answers", quiet=False)

    def test_mistakes_are_explained(self):
        self.passes("errors", quiet=False)

    def test_inactive(self):
        self.passes("inactive")

    def test_restart_keeps_the_place(self):
        self.passes("restart")
        self.assertEqual((0, "r1", "b", ["p"]), tuple(self.left_behind[k] for k in ("at", "round", "take", "kept")))

    def test_overlay_keys_and_pause(self):
        self.passes("keys")

    def test_overlay_pad_mouse_and_touch(self):
        self.passes("pointer")

    def test_overlay_and_typing(self):
        self.passes("typing")

    def test_exact_values_and_the_games_own_changes(self):
        self.passes("values")

    def test_what_they_had_survives_a_restart(self):
        self.passes("held")

    def test_a_round_for_newer_code_waits_for_a_restart(self):
        self.passes("newer")

    def test_several_objects_on_one_dial(self):
        self.passes("several")

    def test_only_play_time_counts(self):
        self.passes("seconds")

    def test_a_blind_test_writes_only_what_the_takes_move(self):
        self.passes("blind")

    def test_a_new_level_after_a_round_landed(self):
        self.passes("level")

    def test_colors_brighter_than_a_file_can_say(self):
        self.passes("glow")

    def test_a_game_outside_the_range_of_a_dial(self):
        self.passes("boost")

    def test_a_restart_point_that_resets_a_moved_property(self):
        self.passes("replay")

    def test_an_object_behind_a_path_is_replaced(self):
        self.passes("swap")

    def test_freed_objects_are_forgotten(self):
        self.passes("crowd")

    def test_a_property_the_game_writes_during_a_take(self):
        self.passes("overwritten", quiet=False)
        output = self.results["overwritten"].result()[0]
        noise = [line for line in (output.stdout + output.stderr).splitlines() if line.startswith(NOISE)]
        for dial in ("speed", "lives", "pace"):
            self.assertEqual(1, sum(f"behind {dial} while" in line for line in noise), noise)
        self.assertEqual(3, len(noise), noise)

    def test_one_resource_behind_several_objects(self):
        self.passes("shared")

    def test_a_pause_hook_that_saves_a_bound_value(self):
        self.passes("pausing")

    def test_a_value_set_right_after_binding(self):
        self.passes("spawn")

    def test_an_object_behind_a_path_is_missing_for_a_moment(self):
        self.passes("gone")

    def test_stopping_at_a_menu_keeps_the_place(self):
        self.passes("place")

    def test_the_press_that_closes_a_narrow_panel(self):
        self.passes("narrow")

    def test_overlay_words(self):
        self.passes("words")

    def test_with_the_tool(self):
        steps = self.results["tool"].result()
        if steps is None:
            self.skipTest("node is not installed")
        for name in ("status", "push", "wait", "again", "game"):
            with self.subTest(step=name):
                self.assertEqual(0, steps[name][0], steps[name][1])
        status, reply = json.loads(steps["status"][1]), json.loads(steps["wait"][1])["replies"][-1]
        self.assertEqual({"type": "number", "original": 0, "min": 0, "max": 250}, status["dials"]["hitstop_ms"])
        self.assertTrue(json.loads(steps["push"][1])["applied"])
        self.assertEqual({"hitstop_ms": 77, "trail": True}, reply["values"])
        self.assertEqual({"freeze": 0.7}, reply["amount"])
        self.assertEqual(("more", "less shake, love the freeze"), (reply["action"], reply["note"]))
        self.assertTrue(json.loads(steps["clean"][1])["removed"], steps["clean"][1])

    def test_editor_ignores_the_takes_folder(self):
        folder, done = self.results["editor"].result()
        self.assertTrue((folder / "icon.svg.import").exists(), done.stdout + done.stderr)
        self.assertEqual(["icon.svg"], [p.name for p in (folder / ".takes").iterdir()])


if __name__ == "__main__":
    unittest.main()
