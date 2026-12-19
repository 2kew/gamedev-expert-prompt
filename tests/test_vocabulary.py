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

NOTE = {
    "aliases": ["Sole alignment"],
    "phrases": ["The boots float above the ramp."],
    "definition": "Adjust the leg pose to put the foot on the ground.",
    "try": "Use the surface under each foot as its target.",
    "check": "Stand on a slope and check both heels.",
    "compare": ["Foot IK blending"],
    "url": "https://example.com/foot-ik",
}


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

    def write_notes(self, notes):
        (self.folder / "notes.json").write_text(json.dumps(notes), encoding="utf-8")

    def test_optional_notes_belong_to_exact_rows_and_remain_baseline(self):
        original = vocabulary.load(self.folder)
        self.write_notes({"Foot IK": NOTE, "Hit pause": dict(NOTE, aliases=[], compare=[])})
        rows = vocabulary.load(self.folder)
        self.assertEqual(rows[0], dict(original[0], note=NOTE))
        self.assertEqual(rows[1:-1], original[1:-1])
        code, out, err = self.run_vocabulary("search", "sole-alignment", "--json")
        self.assertEqual((code, err), (0, ""))
        self.assertEqual(json.loads(out), {
            "query": "sole-alignment", "status": "baseline", "results": [rows[0]],
        })
        self.assertEqual(self.names("hit pause"), [])
        self.assertEqual(self.names("floating boots"), ["Foot IK"])
        self.assertEqual(self.names("align the sole"), ["Foot IK"])

    def test_primary_term_then_exact_alias_then_weak_matches(self):
        self.write_notes({"Look-at constraint": dict(NOTE, aliases=["Foot IK", "uneven stairs"])})
        self.assertEqual(self.names("foot-ik"), ["Foot IK", "Look-at constraint", "Foot IK blending"])
        self.assertEqual(self.names("uneven-stairs", "--limit", "1"), ["Look-at constraint"])

    def test_note_details_in_text(self):
        self.write_notes({"Foot IK": NOTE})
        code, out, err = self.run_vocabulary("search", "sole alignment")
        self.assertEqual((code, err), (0, ""))
        self.assertIn("not reviewed", out)
        for field in ("definition", "try", "check", "url"):
            self.assertIn(NOTE[field], out)
        self.assertIn("Also called: Sole alignment", out)
        self.assertIn("Compare: Foot IK blending", out)

    def test_note_validation(self):
        cases = (
            ([], "top level"),
            ({"foot ik": NOTE}, "unknown baseline term"),
            ({"Foot IK": None}, "JSON object"),
            ({"Foot IK": dict(NOTE, reviewed=True)}, "unknown field"),
            ({"Foot IK": dict(NOTE, aliases="sole")}, "array"),
            ({"Foot IK": dict(NOTE, aliases=["sole", " Sole "])}, "repeats"),
            ({"Foot IK": dict(NOTE, aliases=["!!!"])}, "letter or digit"),
            ({"Foot IK": dict(NOTE, phrases=["---"])}, "letter or digit"),
            ({"Foot IK": dict(NOTE, phrases=[])}, "at least one entry"),
            ({"Foot IK": dict(NOTE, phrases=["   "])}, "non-empty"),
            ({"Foot IK": dict(NOTE, check=" ")}, "non-empty"),
            ({"Foot IK": dict(NOTE, check=NOTE["try"])}, "repeats"),
            ({"Foot IK": dict(NOTE, url="http://example.com")}, "https://"),
            ({"Foot IK": dict(NOTE, compare=[{}])}, "array"),
            ({"Foot IK": dict(NOTE, compare=["foot ik blending"])}, "unknown comparison"),
            ({"Foot IK": dict(NOTE, compare=["Foot IK"])}, "itself"),
        )
        for notes, problem in cases:
            with self.subTest(notes):
                self.write_notes(notes)
                code, out, err = self.run_vocabulary("check")
                self.assertEqual((code, out), (1, ""))
                self.assertIn("vocabulary/notes.json", err)
                self.assertIn(problem, err)
        for key in NOTE:
            with self.subTest(key):
                self.write_notes({"Foot IK": {k: v for k, v in NOTE.items() if k != key}})
                self.assertIn(f"missing '{key}'", self.run_vocabulary("check")[2])

    def test_duplicate_json_keys_in_notes_are_errors(self):
        for text in ('{"Foot IK": {}, "Foot IK": {}}', '{"Foot IK": {"try": 1, "try": 2}}'):
            (self.folder / "notes.json").write_text(text, encoding="utf-8")
            self.assertIn("duplicate key", self.run_vocabulary("check")[2])

    def test_notes_cannot_link_outside_vocabulary(self):
        outside = self.folder.parent / "notes.json"
        outside.write_text(json.dumps({"Foot IK": NOTE}), encoding="utf-8")
        self.assertNotIn("note", vocabulary.load(self.folder)[0])
        link = self.folder / "notes.json"
        try:
            link.symlink_to(outside)
        except OSError:
            link.hardlink_to(outside)
        code, out, err = self.run_vocabulary("check")
        self.assertEqual((code, out), (1, ""))
        self.assertIn("without links", err)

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

    def test_glossary_coverage_and_comparisons(self):
        rows = vocabulary.load()
        complete = [r for r in rows if "definition" in r]
        self.assertGreaterEqual(len(complete), 1198)
        names = {r["term"] for r in complete}
        for r in complete:
            self.assertIn(r["related"], names)
            self.assertNotEqual(r["term"], r["related"])
            self.assertEqual(len({r[k] for k in ("request", "definition", "implementation", "check")}), 4)
        for field in ("definition", "implementation", "check"):
            self.assertEqual(len({r[field] for r in complete}), len(complete))

    def test_incomplete_glossary_cannot_claim_review(self):
        f = self.folder / "animation.md"
        original = ANIMATION.replace(vocabulary.WARNING, vocabulary.GLOSSARY)
        f.write_text(original, encoding="utf8")
        self.assertIn("six glossary fields", self.run_vocabulary("check")[2])
        header = "\n".join(("# Motion", vocabulary.GLOSSARY, "## Terrain",
                           vocabulary.FULL_HEADER, vocabulary.FULL_DIVIDER))
        for other in ("Foot IK", "Absent"):
            f.write_text(header + "\n| Foot IK | Plant feet | Adjust feet on steps. | "
                         "Trace below each foot. | Check for sole gaps. | " + other + " |", encoding="utf8")
            self.assertIn("compare a different", self.run_vocabulary("check")[2])

    def test_technical_requests_find_distinct_suggestions(self):
        terms, _ = gamedev.load(gamedev.DATA_DIR)
        rows = vocabulary.load()
        for query, expected in (
            ("god rays", "Light shafts"),
            ("visible flashlight beam", "Volumetric lighting"),
            ("light beams in fog", "Volumetric lighting"),
            ("show the beam without a halo", "Volumetric lighting"),
            ("show the beam", "Volumetric lighting"),
            ("AO", "Ambient occlusion"),
            ("PBR", "Physically based rendering"),
            ("soft halo around headlights", "Bloom"),
            ("the bulb itself should glow", "Emissive material"),
            ("SSR", "Screen space reflections"),
            ("cut the low rumble from dialogue", "High-pass filter"),
            ("actor dormancy", "Network dormancy"),
        ):
            with self.subTest(query):
                response = vocabulary.search_result(query, rows, terms, limit=1)
                self.assertEqual(response["status"], "glossary")
                row = response["results"][0]
                self.assertEqual(row["term"], expected)
                self.assertTrue(row["note"]["compare"])
                self.assertNotIn("id", row)


if __name__ == "__main__":
    unittest.main()
