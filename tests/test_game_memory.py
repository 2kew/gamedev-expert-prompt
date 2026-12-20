"""Exercise the portable memory store on isolated game directories."""

import errno
import json
import os
from pathlib import Path
import stat
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import game_memory as memory


class MemoryTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.base = Path(temporary.name).resolve()
        self.root = self.base / "Example Game"
        self.root.mkdir()
        self.folder = self.root / ".gamedev"
        self.path = self.folder / "memory.json"

    def cli(self, action, *args):
        return [sys.executable, "-I", memory.__file__, action, str(self.root), *args]

    def test_read_never_creates_or_discovers_other_memory(self):
        empty = {"schema_version": 1, "revision": 0, "entries": []}
        memory.put(self.base, "profile", "engine", "Godot", revision=0)
        self.assertEqual(empty, memory.read(self.root))
        output = subprocess.check_output(self.cli("show"), cwd=self.base)
        self.assertEqual(empty, json.loads(output))
        self.assertEqual([], list(self.root.iterdir()))
        with self.assertRaises((OSError, ValueError)):
            memory.read(self.root / "missing")
        self.assertEqual([], list(self.root.iterdir()))

    def test_agent_handoff_and_portable_snapshot(self):
        items = [
            ("profile", "engine", "Godot 4"),
            ("profile", "platform", "Steam Deck"),
            ("profile", "camera", "Side view"),
            ("profile", "style", "Papier découpé"),
            ("decision", "camera", "Follow the player after landing."),
            ("constraint", "accessibility", "No screen shake"),
            ("reference", "timing", "Footage/landing.mp4"),
            ("budget", "fps", 60),
            ("experiment", "delay-1", {"delay_ms": 50, "enabled": True, "notes": None}),
            ("playtest", "first-run", {"ratings": [3, 4.5], "notes": {"landing": "clear"}}),
        ]
        for revision, item in enumerate(items):
            saved = memory.put(self.root, *item, revision=revision)
        self.assertEqual(len(items), saved["revision"])
        self.assertIn("Papier découpé", self.path.read_text(encoding="utf-8"))
        self.assertNotIn(str(self.root), self.path.read_text(encoding="utf-8"))
        other = self.base / "Other"
        (other / ".gamedev").mkdir(parents=True)
        (other / ".gamedev" / "memory.json").write_bytes(self.path.read_bytes())
        self.assertEqual(saved, memory.read(other))
        self.assertEqual(["memory.json"], os.listdir(other / ".gamedev"))
        self.assertEqual(saved, json.loads(subprocess.check_output(self.cli("show"))))
        changed = memory.put(other, "profile", "camera", "Top-down", revision=len(items))
        self.assertEqual(len(items), len(changed["entries"]))
        self.assertEqual("Top-down", changed["entries"][2]["value"])
        self.assertEqual(items[4][2], changed["entries"][4]["value"])
        self.assertEqual(saved, memory.read(self.root))

    def test_forget_last_preserves_revision_and_rejects_stale_edits(self):
        memory.put(self.root, "budget", "fps", 60, revision=0)
        memory.put(self.root, "budget", "fps", 30, revision=1)
        before = self.path.read_bytes()
        with self.assertRaisesRegex(ValueError, "Stale"):
            memory.forget(self.root, "budget", "fps", revision=1)
        with self.assertRaisesRegex(ValueError, "No such"):
            memory.forget(self.root, "profile", "fps", revision=2)
        self.assertEqual(before, self.path.read_bytes())
        saved = memory.forget(self.root, "budget", "fps", revision=2)
        self.assertEqual([], saved["entries"])
        self.assertEqual(3, saved["revision"])
        with self.assertRaisesRegex(ValueError, "Stale"):
            memory.put(self.root, "budget", "fps", 90, revision=0)
        self.assertEqual(saved, memory.read(self.root))

    def test_nested_input_is_copied_during_validation(self):
        shared = [{"frames": 3}]
        value = {"left": shared, "right": shared}
        expected = {"left": [{"frames": 3}], "right": [{"frames": 3}]}
        save = memory._save

        def mutate_before_save(folder, snapshot):
            shared[0]["frames"] = float("inf")
            value.clear()
            save(folder, snapshot)

        with patch.object(memory, "_save", mutate_before_save):
            saved = memory.put(self.root, "playtest", "jump", value, revision=0)
        result = saved["entries"][0]["value"]
        self.assertEqual(expected, result)
        result["left"][0]["frames"] = 4
        self.assertEqual(3, result["right"][0]["frames"])
        self.assertEqual(expected, memory.read(self.root)["entries"][0]["value"])
        repeated = [0] * 16
        with self.assertRaisesRegex(ValueError, "256 values"):
            memory.put(self.root, "experiment", "large", {"runs": [repeated] * 16}, revision=1)

    def test_float_underflow_rejected_before_rewrite(self):
        memory.put(self.root, "experiment", "jump", {"n": 1.25}, revision=0)
        original = self.path.read_bytes()
        for literal in (b"1e-999", b"-4.2E-400", b"0." + b"0" * 350 + b"1"):
            damaged = original.replace(b"1.25", literal)
            self.path.write_bytes(damaged)
            with self.subTest(literal=literal):
                with self.assertRaisesRegex(ValueError, "underflows"):
                    memory.read(self.root)
                with self.assertRaisesRegex(ValueError, "underflows"):
                    memory.put(self.root, "budget", "fps", 60, revision=1)
                self.assertEqual(damaged, self.path.read_bytes())
        self.path.write_bytes(original)
        cmd = self.cli("put", "budget", "fps", "1e-999", "--json", "--revision", "1")
        result = subprocess.run(cmd, capture_output=True)
        self.assertEqual(2, result.returncode)
        self.assertIn(b"underflows", result.stderr)
        self.assertEqual(original, self.path.read_bytes())
        self.assertEqual([0, 0, 5e-324], memory._parse("[0e-999,-0.0E+99,5e-324]"))

    def test_cli_typed_values_and_errors(self):
        for revision, (category, key, value) in enumerate([
            ("profile", "camera", "Top down"),
            ("budget", "fps", 60),
            ("playtest", "jumps", {"completed": 5}),
        ]):
            args = [value] if isinstance(value, str) else [json.dumps(value), "--json"]
            cmd = self.cli("put", category, key, *args, "--revision", str(revision))
            result = json.loads(subprocess.check_output(cmd))
            self.assertEqual(value, result["entries"][-1]["value"])
        for args in ([], ["--revision", "1"], ["--revision", "3", "--json"]):
            cmd = self.cli("put", "profile", "engine", "Godot", *args)
            result = subprocess.run(cmd, capture_output=True)
            self.assertEqual(2, result.returncode)
            self.assertNotIn(b"Traceback", result.stderr)
            self.assertFalse(result.stdout)
        cmd = self.cli("forget", "budget", "fps", "--revision", "3")
        self.assertEqual(4, json.loads(subprocess.check_output(cmd))["revision"])

    def test_data_is_inert(self):
        marker = self.base / "touched"
        text = f"__import__('pathlib').Path({str(marker)!r}).touch()"
        memory.put(self.root, "reference", "example", text, revision=0)
        self.assertEqual(text, memory.read(self.root)["entries"][0]["value"])
        self.assertFalse(marker.exists())

    def test_bad_inputs(self):
        cycle = {}
        cycle["again"] = cycle
        bad = [
            ("unknown", "key", "value"), ([], "key", "value"), ("decision", "key", " \n"),
            ("profile", "style", None), ("profile", "engine", {"name": "Godot"}),
            ("profile", "style", "bad\0"), ("decision", "a", "\ud800"),
            ("budget", "fps", -1), ("budget", "fps", True), ("budget", "fps", float("nan")),
            ("playtest", "a", []), ("playtest", "a", {}), ("experiment", "a", cycle),
            ("experiment", "a", {1: "bad"}), ("experiment", "a", {" ": 2}),
            ("experiment", "a", {"data": (1, 2)}), ("experiment", "a", {"n": float("inf")}),
            ("experiment", "a", {"data": [1] * 256}), ("experiment", "a", {"n": 2**53}),
            ("decision", "a", "x" * 4097),
        ]
        for key in ("", "a/b", "..", "..\\file", "Key", "a\n", "a" * 65, None):
            bad.append(("decision", key, "text"))
        for args in bad:
            with self.subTest(args=args), self.assertRaises(ValueError):
                memory.put(self.root, *args, revision=0)
        for revision in (None, -1, 2**53, False, "0", 0.0):
            with self.subTest(revision=revision), self.assertRaises(ValueError):
                memory.put(self.root, "budget", "fps", 60, revision=revision)
        self.assertFalse(self.folder.exists())

    def test_corruption_and_future_versions_are_never_overwritten(self):
        valid = memory.put(self.root, "budget", "fps", 60, revision=0)
        entry = valid["entries"][0]
        malformed = [
            b"", b"\xff", b"[]", b'{"schema_version":1,"schema_version":1,"revision":1,"entries":[]}',
            b"[" * 2000 + b"]" * 2000, b" " * (memory.MAX_BYTES + 1),
        ]
        for changes in [
            {"schema_version": 2}, {"schema_version": True}, {"revision": True}, {"revision": 0},
            {"extra": 1}, {"entries": {}}, {"entries": [entry, entry]}, {"entries": [1]},
            {"entries": [{**entry, "extra": 1}]}, {"entries": [{**entry, "value": float("nan")}]},
            {"entries": [{**entry, "key": "../bad"}]}, {"entries": [{**entry, "value": "x" * 4097}]},
        ]:
            malformed.append(json.dumps({**valid, **changes}).encode())
        for index, data in enumerate(malformed):
            self.path.write_bytes(data)
            with self.subTest(index=index):
                with self.assertRaises(ValueError):
                    memory.read(self.root)
                with self.assertRaises(ValueError):
                    memory.put(self.root, "budget", "fps", 90, revision=1)
                self.assertEqual(data, self.path.read_bytes())

    def test_write_limits_and_io_failure_preserve_original(self):
        memory.put(self.root, "profile", "engine", "Unity", revision=0)
        original = self.path.read_bytes()
        files = set(self.folder.iterdir())
        for limit, bound in (("MAX_BYTES", len(original)), ("MAX_ENTRIES", 1)):
            with patch.object(memory, limit, bound), self.assertRaises(ValueError):
                memory.put(self.root, "budget", "fps", 60, revision=1)
        for operation in ("fsync", "replace"):
            with patch.object(os, operation, side_effect=OSError("disk error")), self.assertRaises(OSError):
                memory.forget(self.root, "profile", "engine", revision=1)
            self.assertEqual(original, self.path.read_bytes())
            self.assertEqual(files, set(self.folder.iterdir()))
        self.assertEqual(2, memory.put(self.root, "budget", "fps", 60, revision=1)["revision"])

    def test_sync_first_creation_and_each_replacement(self):
        events = []

        def sync(directory):
            revision = memory.read(self.root)["revision"]
            events.append((directory, revision))
            if revision == 2:
                raise OSError(errno.EIO, "directory sync failed")

        with patch.object(memory, "_sync_directory", sync):
            memory.put(self.root, "budget", "fps", 60, revision=0)
            with self.assertRaisesRegex(OSError, "directory sync failed"):
                memory.forget(self.root, "budget", "fps", revision=1)
        self.assertEqual([(self.root, 0), (self.folder, 1), (self.folder, 2)], events)
        self.assertEqual(2, memory.read(self.root)["revision"])
        self.assertFalse(list(self.folder.glob(".memory-*.tmp")))

    @unittest.skipUnless(os.name == "posix", "POSIX directory fsync")
    def test_posix_permissions_and_directory_sync(self):
        with patch.object(os, "fsync", wraps=os.fsync) as sync:
            memory.put(self.root, "budget", "fps", 60, revision=0)
        self.assertEqual(3, sync.call_count)
        self.assertEqual(0, self.path.stat().st_mode & 0o077)
        with patch.object(os, "fsync", side_effect=OSError(errno.EINVAL, "unsupported")):
            memory._sync_directory(self.folder)
        with patch.object(os, "fsync", side_effect=OSError(errno.EIO, "disk error")):
            with self.assertRaises(OSError):
                memory._sync_directory(self.folder)

    @unittest.skipUnless(os.name == "nt", "Windows file permissions")
    def test_windows_acl_before_content_and_after_replacement(self):
        self.folder.mkdir()
        powershell = Path(os.environ["SystemRoot"]) / "System32/WindowsPowerShell/v1.0/powershell.exe"
        inspect = r"""
            $ErrorActionPreference = 'Stop'
            $acl = Get-Acl -LiteralPath $env:MEMORY_FILE
            $sid = [Security.Principal.SecurityIdentifier]
            $me = [Security.Principal.WindowsIdentity]::GetCurrent().User
            $rules = $acl.GetAccessRules($true, $true, $sid)
            if (!$acl.AreAccessRulesProtected -or $acl.GetOwner($sid) -ne $me -or
                $rules.Count -ne 1 -or $rules[0].IdentityReference -ne $me -or
                $rules[0].IsInherited -or $rules[0].AccessControlType -ne 'Allow' -or
                $rules[0].FileSystemRights -ne 'FullControl') { throw 'Expected private user ACL' }
        """

        def assert_private(path):
            subprocess.run([powershell, "-NoProfile", "-NonInteractive", "-Command", inspect],
                           env={**os.environ, "MEMORY_FILE": str(path)}, check=True, timeout=15)

        create = memory._private_temp

        def inspect_empty(folder):
            fd, path = create(folder)
            try:
                self.assertEqual(0, os.fstat(fd).st_size)
                assert_private(path)
            except BaseException:
                os.close(fd)
                path.unlink()
                raise
            return fd, path

        with patch.object(memory, "_private_temp", inspect_empty):
            memory.put(self.root, "budget", "fps", 60, revision=0)
            assert_private(self.path)
            memory.put(self.root, "budget", "fps", 30, revision=1)
            assert_private(self.path)

    @unittest.skipUnless(os.name == "nt", "Windows file permissions")
    def test_windows_no_persistent_acl_fails_before_writing(self):
        memory.put(self.root, "budget", "fps", 60, revision=0)
        before = self.path.read_bytes()
        # Report success with the filesystem flags left at zero.
        with patch.object(memory._kernel, "GetVolumeInformationByHandleW", return_value=1), \
                patch.object(memory.msvcrt, "open_osfhandle") as transfer:
            with self.assertRaisesRegex(PermissionError, "persistent"):
                memory.put(self.root, "budget", "fps", 30, revision=1)
            transfer.assert_not_called()
        self.assertEqual(before, self.path.read_bytes())
        self.assertFalse(list(self.folder.glob(".memory-*.tmp")))

    def test_relative_parent_path(self):
        sibling = self.base / "tools"
        sibling.mkdir()
        cmd = self.cli("put", "budget", "fps", "60", "--json", "--revision", "0")
        cmd[4] = os.path.join("..", self.root.name)
        saved = json.loads(subprocess.check_output(cmd, cwd=sibling))
        self.assertEqual(saved, memory.read(self.root))
        self.assertEqual(saved, memory.read(sibling / ".." / self.root.name))

    def test_parent_component_cannot_hide_link(self):
        outside = self.base / "Other"
        outside.mkdir()
        link = self.root / "alias"
        try:
            link.symlink_to(outside, target_is_directory=True)
        except OSError as error:
            self.skipTest(str(error))
        with self.assertRaisesRegex(ValueError, "links"):
            memory.read(link / "..")
        with self.assertRaisesRegex(ValueError, "links"):
            memory.put(link / "..", "budget", "fps", 60, revision=0)
        self.assertFalse(self.folder.exists())
        self.assertFalse((self.base / ".gamedev").exists())

    def test_refuse_symlinks_including_broken_and_ancestor_links(self):
        outside = self.base / "Other"
        outside.mkdir()
        link = self.root / "alias"
        try:
            link.symlink_to(outside, target_is_directory=True)
        except OSError as error:
            self.skipTest(str(error))
        (outside / "child").mkdir()
        self.folder.symlink_to(outside, target_is_directory=True)
        for root in (self.root, link, link / "child"):
            with self.assertRaises(ValueError):
                memory.read(root)
            with self.assertRaises(ValueError):
                memory.put(root, "profile", "style", "Ink", revision=0)
        self.folder.unlink()
        self.folder.mkdir()
        self.path.symlink_to(outside / "missing")
        with self.assertRaises(ValueError):
            memory.read(self.root)
        with self.assertRaises(ValueError):
            memory.put(self.root, "profile", "style", "Ink", revision=0)
        self.assertEqual(["child"], os.listdir(outside))

    def test_refuse_hard_links_and_nonregular_files(self):
        outside = self.base / "external"
        outside.write_bytes(b"")
        self.folder.mkdir()
        for path in (self.path, self.folder / ".memory.lock"):
            try:
                os.link(outside, path)
            except OSError as error:
                self.skipTest(str(error))
            with self.assertRaisesRegex(ValueError, "hard links"):
                memory.put(self.root, "budget", "fps", 60, revision=0)
            path.unlink()
            if path == self.path:
                (self.folder / ".memory.lock").unlink(missing_ok=True)
        self.assertEqual(b"", outside.read_bytes())
        self.path.mkdir()
        with self.assertRaises(ValueError):
            memory.read(self.root)

    def test_reparse_attribute(self):
        info = SimpleNamespace(st_mode=stat.S_IFDIR, st_file_attributes=stat.FILE_ATTRIBUTE_REPARSE_POINT)
        with self.assertRaisesRegex(ValueError, "reparse"):
            memory._check(info, directory=True)

    def test_lock_blocks_other_writers_but_not_readers(self):
        script = "import game_memory as g; g.LOCK_TIMEOUT = 0; g.main()"
        args = self.cli("put", "budget", "fps", "60", "--revision", "0")[3:]
        with memory._writer(self.folder):
            result = subprocess.run([sys.executable, "-B", "-c", script, *args], capture_output=True,
                                    cwd=Path(memory.__file__).parent, timeout=10)
            self.assertEqual(2, result.returncode)
            self.assertIn(b"busy", result.stderr)
            self.assertEqual(0, memory.read(self.root)["revision"])
        self.assertEqual(1, memory.put(self.root, "budget", "fps", 60, revision=0)["revision"])

    def test_two_processes_need_different_revisions(self):
        cmd = self.cli("put", "budget", "fps", "60", "--revision", "0")
        with subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE) as first:
            second = subprocess.run(cmd, capture_output=True, timeout=10)
            _, errors = first.communicate(timeout=10)
        self.assertEqual([0, 2], sorted([first.returncode, second.returncode]))
        self.assertIn(b"Stale revision", errors + second.stderr)
        self.assertEqual(1, memory.read(self.root)["revision"])
