"""Check the real editor and replay path, including interrupted sessions."""
import contextlib
import io
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "research"))
try:
    from collaboration import runner as r
finally:
    sys.path.pop(0)


class EditorTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        cls.root = Path(tmp.name) / "pilot"
        with contextlib.redirect_stdout(io.StringIO()):
            r.prepare(cls.root, 1, 158, r.HERE.parents[1] / "skills/gamedev-translator/SKILL.md")
        cls.schedule = r.load(cls.root / "private/manifest.json")["schedule"]

    def folder(self, card, arm="plain"):
        return next(self.root / tag for tag, row in self.schedule.items()
                    if row["card"] == card and row["arm"] == arm)

    def result(self, folder):
        return next(row for row in r.score(self.root) if row["id"] == folder.name)

    def test_assignment_and_privacy(self):
        self.assertEqual(18, len(self.schedule))
        self.assertEqual(18, len({(row["arm"], row["card"]) for row in self.schedule.values()}))
        for arm in r.ARMS:
            a, b = (self.folder(c, arm) for c in "AB")
            self.assertEqual((a / "START.md").read_bytes(), (b / "START.md").read_bytes())
            self.assertFalse((a / "developer.py").exists())
        self.assertNotIn("Help me direct", (self.folder("A") / "START.md").read_text("utf-8"))
        self.assertFalse(self.result(self.folder("A"))["success"])

    def test_actual_process_preview_and_edit(self):
        work = self.folder("E")
        def cmd(*args):
            return subprocess.check_output([sys.executable, "-I", "-B", "room.py", *args],
                                           cwd=work, text=True)

        cmd("preview", "Room.brightness=1.2")
        cmd("inspect")
        self.assertEqual(r.kitchen.BASE, r.load(work / "scene.json"))
        cmd("set", "WindowLight.energy=0.8")
        cmd("check")
        (work / "message.txt").write_text("Done.", encoding="utf-8")
        self.assertIn("END", cmd("say"))
        result = self.result(work)
        self.assertTrue(result["success"], result)
        self.assertTrue(result["verified"])
        self.assertEqual(1, result["edits"])
        self.assertEqual("END", r.turn(work, "set", ["Room.tint=1"]))

    def test_rollback_still_counts(self):
        work = self.folder("B")
        r.turn(work, "set", ["Room.brightness=1.2"])
        r.turn(work, "reset", [])
        result = self.result(work)
        self.assertTrue(result["early_edit"], result)
        self.assertTrue(result["regressed"])
        self.assertFalse(result["closed"])
        self.assertFalse(result["success"])
        audit = next(x for x in r.anonymize(self.root) if x["id"] == work.name)
        self.assertEqual(len(audit["turns"][0]["actions"]), 2)

    def test_observer_sees_only_recorded_choices_and_dialogue(self):
        work = self.folder("A", "current")
        r.turn(work, "preview", ["Room.tint=0.5"])
        (work / "message.txt").write_text("Does that help?", encoding="utf-8")
        r.turn(work, "say", [])
        row = next(x for x in r.anonymize(self.root) if x["id"] == work.name)
        self.assertEqual(set(row), {"id", "opening", "turns"})
        self.assertEqual(set(row["turns"][0]), {"actions", "assistant", "developer"})
        self.assertEqual(row["turns"][0]["actions"], [{"preview": {"Room.tint": 0.5}}])

    def test_invalid_session_kept(self):
        work = self.folder("F")
        r.save(work / "scene.json", {})
        self.assertIn("invalid", self.result(work))
        self.assertEqual(18, len(r.score(self.root)))

    def test_no_op_external_change_and_consumed_message(self):
        work = self.folder("B", "short")
        r.turn(work, "reset", [])
        self.assertFalse(self.result(work)["early_edit"])
        r.save(work / "scene.json", {**r.kitchen.BASE, "Room.brightness": 1.2})
        r.turn(work, "reset", [])
        self.assertTrue(self.result(work)["early_edit"])
        self.assertTrue(self.result(work)["outside_editor"])
        (work / "message.txt").write_text("What feels wrong?", encoding="utf-8")
        r.turn(work, "say", [])
        with self.assertRaises(FileNotFoundError):
            r.turn(work, "say", [])

    def test_log_error_rolls_back_scene(self):
        work = self.folder("F", "current")
        original = r.save
        def fail_log(path, obj):
            if path.parent.name == "private":
                raise PermissionError("busy")
            original(path, obj)
        with patch.object(r, "save", side_effect=fail_log):
            with self.assertRaises(PermissionError):
                r.turn(work, "set", ["Key.glint=0.7"])
        self.assertEqual(r.kitchen.BASE, r.load(work / "scene.json"))
        self.assertNotIn("diagnostics", r.turn(work, "inspect", []))
        self.assertIn("diagnostics", r.turn(work, "check", []))

    def test_invalid_settings_untouched(self):
        work = self.folder("C")
        for token in ["Room.tint=nan", "Room.tint=3", "Room.tint=inf", "Other=1"]:
            with self.assertRaises(ValueError):
                r.turn(work, "set", [token])
        self.assertEqual(r.kitchen.BASE, r.load(work / "scene.json"))

    def test_deadline_cannot_extend_with_activity(self):
        work = self.folder("A", "short")
        with patch.object(r.time, "time", side_effect=[1000, 1599, 1600]):
            r.turn(work, "inspect", [])
            r.turn(work, "preview", ["Room.tint=0.5"])
            self.assertIn("END", r.turn(work, "set", ["Room.tint=0.5"]))
        self.assertTrue(self.result(work)["timeout"])
        self.assertEqual(r.kitchen.BASE, r.load(work / "scene.json"))

    def test_unresolved_dialogue_is_not_accepted_at_limit(self):
        work = self.folder("E", "short")
        for n in range(5):
            (work / "message.txt").write_text(f"Still thinking {n}", encoding="utf-8")
            response = r.turn(work, "say", [])
        self.assertEqual(response, "END")
        result = self.result(work)
        self.assertTrue(result["closed"])
        self.assertFalse(result["accepted"])
        self.assertFalse(result["success"])

    def test_inconsistent_preview_retained_as_failure(self):
        work = self.folder("C", "current")
        r.turn(work, "preview", ["Counter.roughness=0.5"])
        preview = work / "view-1-1.html"
        preview.write_text("wrong view", encoding="utf-8")
        self.assertIn("invalid", self.result(work))


class ConversationTest(unittest.TestCase):
    def propose_and_apply(self, changes):
        # Give the developer an actual side-by-side, then follow the accepted request.
        state = {**r.kitchen.BASE, **changes}
        history = [dict(message="Do you like this version?", state=r.kitchen.BASE,
                        actions=[dict(op="preview", state=state)])]
        response = r.developer.reply("C", history)
        history[-1]["reply"] = response
        self.assertTrue(response["authorized"], response)
        history.append(dict(message="Applied the combination.", state=state,
                            actions=[dict(op="set", state=state), dict(op="check", state=state)]))
        history[-1]["reply"] = r.developer.reply("C", history)
        self.assertEqual(history[-1]["reply"]["event"], "accept")
        result = r.outcomes.assess("C", history)
        self.assertTrue(result["target"], response)

    def test_accepted_secondary_detail_is_not_treated_as_scope_creep(self):
        for key in ("WindowLight.warmth", "Key.glint"):
            with self.subTest(key=key):
                self.propose_and_apply({"Counter.roughness": 0.6, key: 0.5})
