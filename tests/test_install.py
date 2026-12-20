"""Exercise local installs entirely in temporary game directories."""

import contextlib
import io
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import install
import local_host
from test_vocabulary import EVIDENCE, GLOSSARY, write_evidence, write_vocabulary


class InstallTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.base = Path(directory.name).resolve()
        self.game = self.base / "My Game"
        self.game.mkdir()
        self.agents = self.game / "AGENTS.md"
        self.tool = self.game / install.DEST

    def test_real_command_and_offline_lookup(self):
        def run(*args):
            result = subprocess.run([sys.executable, "-B", *args], cwd=self.game,
                                    capture_output=True, timeout=30)
            self.assertEqual(result.returncode, 0, result.stderr)
            return result.stdout

        (self.game / "project.godot").touch()
        run(install.ROOT / "install.py", self.game)
        self.assertEqual((self.tool / ".gdignore").read_bytes(), b"")
        for name in ("local_host.py", "lessons.py", "inline_guide.py", "teaching.py", "docs/inline.md",
                     "studio.py", "game_memory.py", "project_facts.py", "recipes.py", "diagnostics.py",
                     "game_preview.gd", "game_preview.py", "agent_benchmark.py", "research/agent-tasks.json",
                     *install.inline_guide.ASSETS, install.inline_guide.PAIR_INDEX, *set(local_host.ROUTES.values()),
                     "skills/gamedev-translator/SKILL.md", "project.py", "compose.py", "LICENSE",
                     "vocabulary/patterns.md", "vocabulary/cues.json", "data/terms/design-patterns-36.json",
                     "profiles/catalog.js", "vocabulary/evidence/patterns.json",
                     "vocabulary/evidence/expanded.json", "kit/packs/tabletop.py"):
            self.assertTrue((self.tool / name).is_file(), name)
        self.assertIn(b"landing-recovery", run(install.DEST / "gamedev.py", "graph",
                                              "landing-recovery", "--json"))
        run(install.DEST / "vocabulary.py", "check")
        self.assertIn(b"Light shafts", run(install.DEST / "codex_retrieval.py", "menu", "shaft"))
        answer = json.loads(run(install.DEST / "answer.py", "coyote time", "--project", ".", "--json"))
        self.assertEqual(answer["engine"], "godot")
        self.assertEqual(answer["reviewed"][0]["examples"][0]["title"], "Celeste")
        self.assertGreaterEqual(json.loads(run(install.DEST / "pipeline.py", "status", "--json"))
                                ["candidates"]["game_leads"], 500)
        result = json.loads(run(install.DEST / "vocabulary.py", "search", "god rays", "--json"))
        self.assertEqual(result["results"][0]["term"], "Light shafts")
        self.assertIn("Volumetric lighting", result["results"][0]["note"]["compare"])
        brief = run(install.DEST / "compose.py", "landing-recovery", "--project", ".", "--json")
        self.assertEqual(json.loads(brief)["project"]["engine"], "godot")
        self.assertEqual(install.plan(self.game), {})

    def test_upgrade_only_the_original_instruction_block(self):
        for newline in (b"\r\n", b"\n"):
            def page(block):
                return b"Before\n" + block.replace(b"\n", newline) + b"\nAfter"

            updated = install.instructions(page(install.LEGACY_BLOCK))
            self.assertEqual(updated, page(install.BLOCK))
            self.assertEqual(install.instructions(page(install.LOOKUP_BLOCK)), updated)
            self.assertEqual(install.instructions(updated), updated)
            with self.assertRaises(ValueError):
                install.instructions(page(install.LEGACY_BLOCK.replace(b"gameplay", b"sports")))

    def test_project_skill_is_standalone_and_upgrades_in_place(self):
        self.agents.write_bytes(b"Keep my instructions.\r\n")
        with mock.patch.object(install, "evidence_files", side_effect=AssertionError):
            self.invoke("--skill-only", "--dry-run")
            self.assertFalse(self.tool.exists())
            self.invoke("--skill-only")
            self.assertEqual(install.plan(self.game, skill_only=True), {})
        self.assertEqual({p.relative_to(self.tool).as_posix() for p in self.tool.rglob("*")
                          if p.is_file()}, {*install.SKILL_FILES, ".gdignore", install.MANIFEST})
        original = self.agents.read_bytes()
        self.assertTrue(original.startswith(b"Keep my instructions.\r\n"))
        self.assertEqual(original.count(b"SKILL.md"), 1)
        self.assertIn(install.DEST / "answer.py", install.plan(self.game))
        (self.tool / "skills/gamedev-translator/SKILL.md").write_bytes(b"custom")
        self.assertIn("Preserving local changes", self.invoke("--skill-only", code=1))
        self.assertEqual(original, self.agents.read_bytes())

    def test_refresh_skill_preserves_full_manifest_and_other_files(self):
        source = self.fixture()
        for name in install.SKILL_FILES:
            (source / name).parent.mkdir(exist_ok=True, parents=True)
            (source / name).write_bytes(b"old")
        with mock.patch.object(install, "FILES", [*install.FILES, *install.SKILL_FILES]):
            self.invoke()
            (source / install.SKILL_FILES[1]).write_bytes(b"new")
            (source / "README.md").write_bytes(b"second")
            self.invoke("--skill-only")
            self.assertEqual((self.tool / "README.md").read_bytes(), b"first")
            self.assertEqual((self.tool / install.SKILL_FILES[1]).read_bytes(), b"new")
            self.invoke()
            self.assertEqual((self.tool / "README.md").read_bytes(), b"second")

    def fixture(self):
        source = self.base / "translator"
        (source / "data").mkdir(parents=True)
        (source / "README.md").write_bytes(b"first")
        (source / "data/games.json").write_bytes(b"{}")
        patch = mock.patch.multiple(install, ROOT=source, FILES=["README.md", "data/games.json"])
        patch.start()
        self.addCleanup(patch.stop)
        return source

    def invoke(self, *options, code=0):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            result = install.main([str(self.game), *options])
        self.assertEqual(result, code, err.getvalue())
        return out.getvalue() + err.getvalue()

    def test_preview_repeat_and_update(self):
        source = self.fixture()
        for name in (".local/gaps.json", ".venv-agent/python", "data/private.json",
                     "docs/notes.md", "data/.proposals.lock", "web/secret.js"):
            path = source / name
            path.parent.mkdir(exist_ok=True)
            path.write_bytes(b"private")
        old = b"\xef\xbb\xbf# Game\r\nKeep me"
        self.agents.write_bytes(old)
        self.assertIn("AGENTS.md", self.invoke("--dry-run"))
        self.assertEqual(self.agents.read_bytes(), old)
        self.assertFalse(self.tool.exists())
        self.invoke()
        self.assertEqual({p.relative_to(self.tool).as_posix() for p in self.tool.rglob("*")
                          if p.is_file()}, {*install.FILES, ".gdignore", install.MANIFEST})
        original = self.agents.read_bytes()
        self.assertTrue(original.startswith(old + b"\r\n\r\n"))
        self.assertEqual(original.count(b"SKILL.md"), 1)
        self.agents.write_bytes(original + b"Afterwards")
        (self.tool / "notes.md").write_bytes(b"mine")
        (source / "README.md").write_bytes(b"second")
        self.invoke()
        self.assertEqual((self.tool / "README.md").read_bytes(), b"second")
        self.assertEqual(self.agents.read_bytes(), original + b"Afterwards")
        self.assertEqual((self.tool / "notes.md").read_bytes(), b"mine")
        self.assertEqual(install.plan(self.game), {})

    def test_only_validated_public_evidence_is_installed_and_updated(self):
        source = self.fixture()
        folder = write_vocabulary(source, GLOSSARY)
        install.FILES.append("vocabulary/animation.md")
        citation = write_evidence(folder, [EVIDENCE])
        write_evidence(folder, None, "draft.txt")
        (folder / "evidence" / "nested").mkdir()
        write_evidence(folder, None, "nested/local.json")
        self.invoke()
        destination = self.tool / "vocabulary/evidence/terrain.json"
        self.assertEqual(list(destination.parent.iterdir()), [destination])
        self.assertEqual(destination.read_bytes(), citation.read_bytes())
        self.assertEqual(install.plan(self.game), {})
        write_evidence(folder, [dict(EVIDENCE, game="Other Trip")])
        self.invoke()
        self.assertEqual(destination.read_bytes(), citation.read_bytes())
        destination.write_bytes(b"mine")
        self.assertIn("Preserving local changes", self.invoke(code=1))
        self.assertEqual(destination.read_bytes(), b"mine")
        write_evidence(folder, {"private": True}, "private.json")
        self.assertIn("Invalid vocabulary evidence", self.invoke(code=1))
        self.assertFalse((destination.parent / "private.json").exists())

    def test_retired_evidence_is_preserved_outside_lookup(self):
        source = self.fixture()
        folder = write_vocabulary(source, GLOSSARY)
        install.FILES.append("vocabulary/animation.md")
        citation = write_evidence(folder, [EVIDENCE])
        self.invoke()
        raw = citation.read_bytes()
        citation.unlink()
        destination = self.tool / "vocabulary/evidence/terrain.json"
        destination.write_bytes(b"local")
        self.assertIn("Preserving local changes", self.invoke(code=1))
        destination.write_bytes(raw)
        self.invoke()
        self.assertFalse(destination.exists())
        self.assertEqual([p.read_bytes() for p in destination.parent.glob("*.retired")], [raw])
        self.assertEqual(install.plan(self.game), {})

    def test_conflict_prevents_partial_update(self):
        source = self.fixture()
        self.invoke()
        (source / "README.md").write_bytes(b"second")
        games = self.tool / "data/games.json"
        games.write_bytes(b"mine")
        self.assertIn("games.json", self.invoke(code=1))
        self.assertEqual(games.read_bytes(), b"mine")
        self.assertEqual((self.tool / "README.md").read_bytes(), b"first")

    def test_preserve_existing_unmanaged_files_and_edited_block(self):
        self.fixture()
        self.tool.mkdir(parents=True)
        existing = self.tool / "README.md"
        existing.write_bytes(b"mine")
        self.assertIn("README.md", self.invoke(code=1))
        self.assertEqual(existing.read_bytes(), b"mine")
        self.assertFalse(self.agents.exists())
        existing.unlink()
        self.agents.write_bytes(install.BLOCK.replace(b"SKILL.md", b"custom"))
        self.assertIn("AGENTS.md", self.invoke(code=1))
        self.assertFalse(existing.exists())

    def test_reject_linked_sources_and_targets(self):
        source = self.fixture()
        outside = self.base / "elsewhere"
        outside.mkdir()
        for link in (self.game / "tools", self.agents, source / "docs"):
            with self.subTest(link=link):
                try:
                    link.symlink_to(outside, target_is_directory=True)
                except OSError as exc:
                    self.skipTest(str(exc))
                self.assertIn("reparse point", self.invoke(code=1))
                self.assertFalse(list(outside.iterdir()))
                link.unlink()
        self.assertFalse(self.tool.exists())

    def test_invalid_agents_or_manifest_stops_before_writing(self):
        self.fixture()
        self.agents.write_bytes(b"\xff\xfe#\0")
        self.assertIn("AGENTS.md", self.invoke(code=1))
        self.assertFalse(self.tool.exists())
        self.tool.mkdir(parents=True)
        manifest = self.tool / install.MANIFEST
        self.agents.unlink()
        for value in ({}, {"translator_v1": {}, "mine": 1},
                      {"translator_v1": {"README.md": "z" * 64}},
                      {"translator_v1": {"README.md": 42}}):
            with self.subTest(value=value):
                raw = json.dumps(value).encode()
                manifest.write_bytes(raw)
                self.assertIn("manifest", self.invoke(code=1))
                self.assertEqual(manifest.read_bytes(), raw)
                self.assertFalse(self.agents.exists())

    def test_unmanaged_imports_block_first_install_and_update(self):
        source = self.fixture()
        self.tool.mkdir(parents=True)
        for name in ("json.py", "argparse.pyc", "json.pyd", "json.abi3.so"):
            with self.subTest(name=name):
                path = self.tool / name
                path.touch()
                self.assertIn("Python module", self.invoke(code=1))
                self.assertFalse(self.agents.exists())
                path.unlink()
        (self.tool / "notes.md").touch()
        self.invoke()
        (source / "README.md").write_bytes(b"second")
        package = self.tool / "json"
        package.mkdir()
        (package / "__init__.py").touch()
        self.assertIn("Python package", self.invoke(code=1))
        self.assertEqual((self.tool / "README.md").read_bytes(), b"first")

    def test_managed_kit_does_not_allow_neighboring_modules(self):
        packs = self.tool / "kit" / "packs"
        packs.mkdir(parents=True)
        (packs.parent / "__init__.py").touch()
        (packs / "__init__.py").touch()
        install.check_imports(self.tool)
        (packs / "surprise.py").touch()
        with self.assertRaisesRegex(ValueError, "Unmanaged Python module"):
            install.check_imports(self.tool)

    def test_research_script_neighbors_are_checked(self):
        folder = self.tool / "research"
        folder.mkdir(parents=True)
        (folder / "storefront.py").touch()
        install.check_imports(self.tool)
        (folder / "surprise.py").touch()
        with self.assertRaisesRegex(ValueError, "Unmanaged Python module"):
            install.check_imports(self.tool)

    def test_shadowing_link(self):
        self.fixture()
        self.tool.mkdir(parents=True)
        try:
            (self.tool / "json").symlink_to(self.base, target_is_directory=True)
        except OSError as exc:
            self.skipTest(str(exc))
        self.assertIn("reparse point", self.invoke(code=1))
        self.assertFalse(self.agents.exists())

    def test_unc_refused_before_probing_target(self):
        for unc in (r"\\server\share\game", "//server/share/game"):
            with self.subTest(unc=unc), mock.patch.object(Path, "lstat") as probe:
                self.game = unc
                self.assertIn("UNC", self.invoke("--dry-run", code=1))
                probe.assert_not_called()

    def test_parent_swapped_after_planning(self):
        self.fixture()
        changes = install.plan(self.game)
        outside = self.base / "elsewhere"
        outside.mkdir()
        try:
            (self.game / "tools").symlink_to(outside, target_is_directory=True)
        except OSError as exc:
            self.skipTest(str(exc))
        name = install.DEST / "data/games.json"
        with self.assertRaisesRegex(ValueError, "reparse point"):
            install.write(self.game, name, *changes[name])
        self.assertFalse(list(outside.iterdir()))

    def test_recheck_before_creating_temporary_file(self):
        self.fixture()
        self.tool.mkdir(parents=True)
        outside = self.base / "elsewhere"
        outside.mkdir()
        name = install.DEST / "data/games.json"
        change = install.plan(self.game)[name]

        def swap(**kwargs):
            try:
                (self.tool / "data").symlink_to(outside, target_is_directory=True)
            except OSError as exc:
                self.skipTest(str(exc))

        with mock.patch.object(Path, "mkdir", side_effect=swap), \
                mock.patch.object(tempfile, "NamedTemporaryFile") as create:
            with self.assertRaisesRegex(ValueError, "reparse point"):
                install.write(self.game, name, *change)
            create.assert_not_called()


if __name__ == "__main__":
    unittest.main()
