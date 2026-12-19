import hashlib
import runpy
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
store = SimpleNamespace(**runpy.run_path(str(ROOT / "research/storefront.py")))


def game(name="Just a game", app="12", **changes):
    return {"Name": name, "AppID": app, "Content descriptors": "", "Positive": "340",
            "Categories": "Single-player,Steam Achievements,Keyboard Only Option",
            "Achievements": "7", "About the game": "A game about running a bakery.",
            "Release date": "Mar 12, 2012", **changes}


class StoreTest(unittest.TestCase):
    def test_category_not_user_tag_or_free_text(self):
        self.assertFalse(list(store.extract([game(Categories="Single-player,No Keyboard Only Option",
                                                  Tags="Steam Achievements")])))
        records = {r[0]: r for r in store.extract([game()])}
        self.assertEqual(set(records), {"Achievement", "Keyboard accessibility"})
        self.assertIn("7 Steam achievements", records["Achievement"][5])
        self.assertIn("AppID 12", records["Keyboard accessibility"][3])
        self.assertIn("listing", records["Keyboard accessibility"][5])
        self.assertEqual(records["Keyboard accessibility"][2], "https://store.steampowered.com/app/12/")

    def test_declines_ambiguous_or_incomplete_rows(self):
        for row in (game("Someone's Playtest"), game("Hello\nthere"), game(app="../other"),
                    game(**{"Release date": "Coming soon"}), game(Positive="0"),
                    game(**{"Content descriptors": "1,5"}), game(**{"About the game": ""})):
            self.assertEqual(list(store.extract([row])), [])
        self.assertNotIn("Achievement", {r[0] for r in store.extract([game(Achievements="0")])})

    def test_repeat_titles_and_categories_are_not_more_evidence(self):
        rows = [game("Race!", Categories="Single-player,Steam Cloud,Steam Cloud", Positive="1000"),
                game("Race", "15"), game("Other", "12")]
        self.assertEqual([r[0] for r in store.extract(rows)], ["Cloud synchronization"])
        self.assertEqual(list(store.extract(rows)), list(store.extract(reversed(rows))))

    def test_limit_titles_and_features(self):
        rows = [game(f"Mouse run {i}", str(i), Categories="Single-player,Mouse Only Option")
                for i in range(1, 401)]
        self.assertEqual(len(list(store.extract(rows))), store.MAX_PER_FEATURE)
        self.assertEqual(len(list(store.extract([game(Categories="Multi-player," + ",".join(store.FEATURES))]))),
                         store.MAX_PER_TITLE)

    def test_rare_feature_wins_last_slot_and_equal_popularity_uses_numeric_appid(self):
        common = "Single-player,Mouse Only Option,Keyboard Only Option,Online Co-op"
        rows = [game("Later", "10", Categories=common),
                game("Earlier", "2", Categories=common + ",Steam Achievements")]
        records = list(store.extract(rows))
        self.assertEqual(records[0][:2], ("Achievement", "Earlier"))
        self.assertEqual([r[1] for r in records if r[0] == "Keyboard accessibility"],
                         ["Earlier", "Later"])
        self.assertEqual(records, list(store.extract(reversed(rows))))
        self.assertEqual(sum(r[1] == "Earlier" for r in records), 3)

    def test_snapshot_is_verified_before_parsing(self):
        with tempfile.TemporaryDirectory() as d:
            file = Path(d) / "snapshot.csv"
            file.write_bytes(b"AppID,Name\n1,Example\n")
            with self.assertRaises(ValueError):
                list(store.verified_rows(file))
            digest = hashlib.sha256(file.read_bytes()).hexdigest()
            with mock.patch.dict(store.verified_rows.__globals__, {"DIGEST": digest}):
                self.assertEqual(list(store.verified_rows(file)), [{"AppID": "1", "Name": "Example"}])
