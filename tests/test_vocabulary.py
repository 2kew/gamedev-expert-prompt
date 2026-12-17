"""Tests for the unreviewed baseline vocabulary, mostly against a small fixture."""

import contextlib
import io
import json
import unittest

import gamedev
import vocabulary
from test_gamedev import DataCase

ANIMATION = """\
# Animation

Baseline suggestions only. Check the fit before building.

## Procedural motion

| Term | What someone might ask for |
| --- | --- |
| Foot IK | Keep both feet planted on uneven stairs. |
| Foot IK blending | Fade the foot IK correction in and out. |
| Look-at constraint | Make the head follow whoever is talking. |

## Navigation

| Term | What someone might ask for |
| --- | --- |
| A* search | Walk around walls to reach the player. |
| Hit pause | Freeze for a moment on impact. |
"""


def write_vocabulary(parent, text=ANIMATION):
    folder = parent / "vocabulary"
    folder.mkdir(exist_ok=True)
    (folder / "animation.md").write_text(text, encoding="utf-8")
    (folder / "README.md").write_text("Not a vocabulary file.", encoding="utf-8")
    return folder


class VocabularyTests(DataCase):
    def setUp(self):
        super().setUp()
        self.folder = write_vocabulary(self.data.parent)

    def run_vocabulary(self, *args):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            try:
                code = vocabulary.main(list(args), self.folder, self.data)
            except SystemExit as stop:  # argparse usage errors
                code = stop.code
        return code, out.getvalue(), err.getvalue()

    def names(self, query, *args):
        code, out, err = self.run_vocabulary("search", query, "--json", *args)
        self.assertEqual((code, err), (0, ""))
        return [row["term"] for row in json.loads(out)["results"]]

    def test_json_result(self):
        code, out, _ = self.run_vocabulary("search", "head follows the speaker", "--json")
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(out), {
            "query": "head follows the speaker", "status": "baseline", "results": [{
                "term": "Look-at constraint", "topic": "Procedural motion",
                "request": "Make the head follow whoever is talking.",
                "source": "vocabulary/animation.md",
            }],
        })

    def test_term_topic_and_request_words_match(self):
        self.assertEqual(self.names("constraint"), ["Look-at constraint"])
        self.assertEqual(self.names("navigation"), ["A* search"])
        self.assertEqual(self.names("uneven stairs"), ["Foot IK"])

    def test_exact_name_comes_first_in_any_spacing(self):
        for query in ("Foot IK", "foot-ik", "footik"):
            with self.subTest(query):
                self.assertEqual(self.names(query, "--limit", "1"), ["Foot IK"])
        self.assertEqual(self.names("foot ik"), ["Foot IK", "Foot IK blending"])

    def test_nonsense_finds_nothing(self):
        self.assertEqual(self.names("xyzzy plugh"), [])
        code, out, _ = self.run_vocabulary("search", "xyzzy plugh")
        self.assertEqual(code, 0)
        self.assertIn("No baseline terms", out)

    def test_bare_names_prioritize_all_qualified_meanings(self):
        write_vocabulary(self.data.parent, ANIMATION + (
            "| Camera zone | Change the view in this room. |\n"
            "| Zoning (fighting games) | Keep enemies away. |\n"
            "| Zoning (city building) | Set aside land for houses. |\n"
        ))
        self.assertEqual(self.names("zoning", "--limit", "2"),
                         ["Zoning (fighting games)", "Zoning (city building)"])
        self.assertEqual(self.names("zoning city building")[0], "Zoning (city building)")

    def test_text_output(self):
        _, out, _ = self.run_vocabulary("search", "uneven stairs")
        self.assertIn("not reviewed", out)
        self.assertIn("Foot IK  (Procedural motion, vocabulary/animation.md)", out)

    def test_reviewed_names_ids_and_aliases_are_left_out(self):
        self.assertEqual(self.names("hit pause"), [])  # An alias of hitstop.
        self.combat[0].update(term="Foot IK", aliases=[])
        self.combat[1]["id"] = "look-at-constraint"
        self.save()
        self.assertEqual(self.names("hit pause"), ["Hit pause"])
        self.assertEqual(self.names("foot ik"), ["Foot IK blending"])
        self.assertEqual(self.names("look at constraint"), [])

    def test_check_counts(self):
        code, out, err = self.run_vocabulary("check")
        self.assertEqual((code, err), (0, ""))
        self.assertIn("5 baseline terms, 2 topics, 1 file.", out)
        self.assertIn("1 hidden by a matching reviewed name", out)
        self.assertIn("vocabulary/animation.md - Hit pause", out)
        self.assertIn("gamedev.py graph hitstop", self.run_vocabulary("search", "hit pause")[1])

    def test_check_reports_bad_files(self):
        row = "| Foot IK | Keep both feet planted on uneven stairs. |"
        divider = "| --- | --- |\n| Foot IK |"
        cases = (
            (row, "|  | Keep both feet planted. |", "blank"),
            (row, "| Foot IK |  |", "blank"),
            (row, "| Foot IK | Keep | feet planted. |", "must look like"),
            (row, "| Foot IK | Keep both feet planted.", "must look like"),
            (row, "Foot IK: keep both feet planted.", "must look like"),
            (row, "| ** | Keep both feet planted. |", "letter or digit"),
            (row, "| **Foot IK** | Keep both feet planted. |", "markup"),
            (row, f"{row}\n| foot-ik | Stop the feet sliding. |", "duplicate term 'foot-ik'"),
            (row, f"{row}\n\n| Ragdoll | Go limp. |", "table header"),
            (divider, "| Foot IK |", "below the table header"),
            ("## Navigation", "## Empty\n\n## Navigation", "topic has no terms"),
            ("# Animation\n", "", "must start with"),
            (vocabulary.WARNING, "", "warning is missing"),
            (vocabulary.WARNING, "Verified terms", "warning is missing"),
        )
        for old, new, problem in cases:
            with self.subTest(new):
                self.assertIn(old, ANIMATION)
                write_vocabulary(self.data.parent, ANIMATION.replace(old, new, 1))
                code, out, err = self.run_vocabulary("check")
                self.assertEqual((code, out), (1, ""))
                self.assertRegex(err, rf"vocabulary/animation\.md:\d+: .*{problem}")
                self.assertEqual(err.count("error:"), 1, err)

    def test_duplicates_are_found_across_files(self):
        (self.folder / "zz.md").write_text(ANIMATION, encoding="utf-8")
        code, _, err = self.run_vocabulary("check")
        self.assertEqual((code, err.count("duplicate term")), (1, 5))
        self.assertIn("also at vocabulary/animation.md:9", err)

    def test_unreadable_or_missing_files(self):
        (self.folder / "animation.md").write_bytes(b"\xff\xfe\xff")
        self.assertIn("cannot read", self.run_vocabulary("check")[2])
        (self.folder / "animation.md").unlink()
        code, out, err = self.run_vocabulary("search", "jump")
        self.assertEqual((code, out), (1, ""))
        self.assertIn("no .md files", err)
        self.assertIn("vocabulary.py check", err)

    def test_bad_usage(self):
        for args in (["search", "?!"], ["search", "x" * 501], ["search", "a", "--limit", "0"],
                     ["search", "a", "--limit", "21"], []):
            with self.subTest(args):
                self.assertEqual(self.run_vocabulary(*args)[0], 2)

    def test_published_vocabulary_is_valid(self):
        terms, _ = gamedev.load(gamedev.DATA_DIR)
        rows = vocabulary.load()
        for row in vocabulary.unreviewed(rows, terms)[:1]:
            self.assertEqual(vocabulary.search_result(row["term"], rows, terms)["results"][0], row)


if __name__ == "__main__":
    unittest.main()
