"""Independent, offline fixtures. The pinned half-gigabyte input is optional."""
import contextlib
from io import StringIO
import json
from pathlib import Path
import copy
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest import mock

import profiles

with mock.patch.object(sys, "path", [str(Path(__file__).resolve().parents[1] / "research"), *sys.path]):
    import features


class Profiles(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows = profiles.load()
        cls.sekiro = next(r for r in cls.rows if r["appid"] == 814380)

    def test_documented_and_proposed_are_separate(self):
        rows = profiles.validate([copy.deepcopy(self.sekiro)])
        row = profiles.search("What makes combat in Sekiro responsive?", rows)[0]
        self.assertEqual(profiles.search("814380", rows), [row])
        self.assertEqual(profiles.search("Sek", rows), [])
        self.assertIn("audio", row["unknown"])
        self.assertGreaterEqual(len(row["facts"]), 10)
        self.assertIn("Interpretation", row["analysis"][0])
        self.assertIn("unknown", row["analysis"][0])
        self.assertIn("Proposed", row["analysis"][1])
        self.assertTrue(all(f["url"].startswith(profiles.SUPPORT) for f in row["facts"]))

    def test_cli(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "games.json"
            path.write_bytes(json.dumps([self.sekiro]).encode())
            out = StringIO()
            with contextlib.redirect_stdout(out):
                self.assertEqual(profiles.main(["--file", str(path), "Sekiro", "--json"]), 0)
            self.assertEqual(json.loads(out.getvalue()), [copy.deepcopy(self.sekiro)])

    def test_profile_safety(self):
        for change in (
            lambda r: r.update(unknown=[]),
            lambda r: r.update(game="<b>bad</b>"),
            lambda r: r["facts"][0].update(url="https://example.com"),
            lambda r: r["facts"][0].update(url="https://store.steampowered.com/app/1/"),
            lambda r: r["facts"][1].update(r["facts"][0]),
            lambda r: r["facts"][1].update(area="novel"),
            lambda r: r["facts"][1].update(observation="www.bad.invalid"),
            lambda r: r.update(facts=r["facts"][:9]),
        ):
            row = copy.deepcopy(self.sekiro)
            change(row)
            with self.assertRaises(ValueError):
                profiles.validate([row])
        with self.assertRaises(ValueError):
            profiles.validate([copy.deepcopy(self.sekiro)] * 2)

    def test_edition_and_ambiguity(self):
        for title in ("How does Sekiro III play?", "What is Sekiro-2 like?", "Sekiro Remastered"):
            self.assertEqual(profiles.search(title, [self.sekiro]), [])
        self.assertEqual(profiles.search("Sekiro", self.rows, 1), [self.sekiro])

    def test_title_boundaries_and_nested_names(self):
        base = dict(appid=1, game="Subnautica")
        sequel = dict(appid=2, game="Subnautica: Below Zero")
        other = dict(appid=3, game="Hollow Knight")
        rows = [base, sequel, other, self.sekiro]
        query = "How does Subnautica Below Zero play?"
        self.assertEqual(profiles.search(query, rows), [sequel])
        self.assertEqual(profiles.identify(query, rows), sequel)
        self.assertEqual(profiles.identify("Explain Subnautica", rows), base)
        self.assertEqual(profiles.identify("2", rows), sequel)
        self.assertEqual(profiles.identify("Sekiro: Shadows Die Twice", rows), self.sekiro)
        for query in ("Explain Hollow Knight Silksong", "How does Hollow Knight: Silksong play?",
                      "hollow knight silksong", "How does Subnautica Below Zero Deluxe play?",
                      "Sekiro Shadows Die Twice 2", "What makes Sekiro: Shadows Die Twice III hard?",
                      "How does Sekiro Shadows Die Twice Remastered play?"):
            with self.subTest(query=query):
                self.assertEqual(profiles.search(query, rows), [])
                self.assertIsNone(profiles.identify(query, rows))
        query = "Explain Subnautica and Subnautica Below Zero"
        self.assertCountEqual(profiles.search(query, rows), [base, sequel])
        self.assertIsNone(profiles.identify(query, rows))

    def test_shared_alias_does_not_choose_a_game(self):
        rows = [dict(appid=1, game="Red Moon", aliases=["Moon"]),
                dict(appid=2, game="Blue Moon", aliases=["Moon"])]
        for query in ("Moon", "How does Moon play?"):
            self.assertCountEqual(profiles.search(query, rows), rows)
            self.assertIsNone(profiles.identify(query, rows))
        self.assertEqual(profiles.search("Moon", rows, limit=1), [])
        self.assertEqual(profiles.identify("How does Blue Moon play?", rows), rows[1])

    def test_title_words_are_not_query_negation(self):
        rows = [dict(appid=1, game="Oxygen Not Included"), dict(appid=2, game="inZOI")]
        for row in rows:
            self.assertEqual(profiles.identify(f"How does {row['game']} play?", rows), row)
            self.assertIsNone(profiles.identify(f"How do I play without {row['game']}?", rows))

    def test_ambiguous_title_words(self):
        rows = [dict(appid=1, game="It"), dict(appid=2, game="Red Moon"),
                dict(appid=3, game="Red Moon II")]
        self.assertEqual(profiles.search("How does it work?", rows), [])
        self.assertEqual(profiles.search("It", rows), [rows[0]])
        self.assertEqual(profiles.search("What happens in Red Moon II?", rows), [rows[2]])

    def test_profile_questions_distinguish_generic_words_and_editions(self):
        rows = [dict(appid=1, game="Squad"), dict(appid=2, game="Red Moon"),
                dict(appid=3, game="Red Moon II"), dict(appid=4, game="Firewatch")]
        self.assertEqual(profiles.identify("How does exploration in Firewatch work?", rows), rows[3])
        self.assertEqual(profiles.identify("Explain Red Moon II", rows), rows[2])
        self.assertEqual(profiles.identify("Squad", rows), rows[0])
        for text in ("How does my squad move?", "How does Red Moon III play?",
                     "What is different in Red Moon II Remastered?", "Explain Firewatch and Squad",
                     "How do I do this without Firewatch?"):
            self.assertIsNone(profiles.identify(text, rows), text)
        self.assertIsNone(profiles.identify("What makes Sekiro Shadows Die Twice 2 hard?", [self.sekiro]))

    def test_unc_and_directory_links(self):
        with mock.patch.object(Path, "lstat") as probe:
            with self.assertRaisesRegex(ValueError, "UNC"):
                profiles.load(r"\\server\folder\profiles.json")
            probe.assert_not_called()
        with TemporaryDirectory() as tmp:
            alias = Path(tmp) / "linked"
            try:
                alias.symlink_to(profiles.DEFAULT.parent, target_is_directory=True)
            except OSError as error:
                self.skipTest(str(error))
            with self.assertRaisesRegex(ValueError, "links"):
                profiles.load(alias / profiles.DEFAULT.name)

    def test_no_steam_examples_cannot_pass(self):
        with self.assertRaisesRegex(ValueError, "No Steam"):
            features.audit([], [self.sekiro])

    def test_publisher_offsets_count_decoded_characters(self):
        record = {"AppID": "42", "Name": "Garden Quest", "About the game": "Élan 🦋. Find keys."}
        note = {"url": "https://store.steampowered.com/app/42/",
                "locator": "Steam snapshot 6acd6844, AppID 42, About the game [8,17)"}
        profile = {"appid": 42, "game": "Garden Quest", "facts": [note]}
        pattern = dict(note, game="Garden Quest (Steam 42)")
        self.assertEqual(features.audit([record], [profile, self.sekiro], [pattern]), 2)
        for fixture in ([], [dict(record, Name="Other")], [dict(record, **{"About the game": "Short"})]):
            with self.assertRaises(ValueError):
                features.audit(fixture, [profile])
        note["locator"] = note["locator"].replace("42", "43")
        with self.assertRaises(ValueError):
            features.audit([record], [profile])


if __name__ == "__main__":
    unittest.main()
