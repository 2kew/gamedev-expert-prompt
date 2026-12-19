import hashlib
import json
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

    def test_broader_cohort_keeps_explicit_feature_and_review_requirements(self):
        many = "Multi-player," + ",".join(store.FEATURES)
        rows = [game("Nine", "9", Positive="9", Categories=many),
                game("Ten", "10", Positive="10", Categories=many),
                game("Hidden", "11", Positive="999", **{"Content descriptors": "5"})]
        self.assertEqual(list(store.extract(rows)), [])
        result = list(store.extract(rows, expanded=True))
        self.assertEqual(len(result), 6)
        self.assertEqual({r[1] for r in result}, {"Ten"})
        self.assertEqual(len({r[0] for r in result}), 6)

    def test_snapshot_is_verified_before_parsing(self):
        with tempfile.TemporaryDirectory() as d:
            file = Path(d) / "snapshot.csv"
            file.write_bytes(b"AppID,Name\n1,Example\n")
            with self.assertRaises(ValueError):
                list(store.verified_rows(file))
            digest = hashlib.sha256(file.read_bytes()).hexdigest()
            with mock.patch.dict(store.verified_rows.__globals__, {"DIGEST": digest}):
                self.assertEqual(list(store.verified_rows(file)), [{"AppID": "1", "Name": "Example"}])

    def test_supplement_replays_review_date_and_filters_existing_pairs(self):
        rows = [game("One Game"), game("Blip (Open Alpha)", "2"),
                game("VR Benchmark Kanojo", "3"), game("Saint Paul Pre-Alpha", "4")]
        with tempfile.TemporaryDirectory() as d:
            directory = Path(d)
            for name in ("localization-user-research", "multiplayer-communities", "systems", "technology"):
                (directory / f"{name}.json").write_text("[]", encoding="utf-8")
            (directory / "storefront.json").write_text(json.dumps([
                {"term": "Achievement", "game": "one game!"}]), encoding="utf-8")
            records = list(store.supplement(rows, directory))
            self.assertEqual([(r["term"], r["game"], r["reviewed"]) for r in records],
                             [("Keyboard accessibility", "One Game", "2026-12-18")])

    def test_cli_supplement_serialization(self):
        import io
        import sys
        buffer = io.BytesIO()
        stream = io.TextIOWrapper(buffer, encoding="utf-8")
        row = game("Voyage™ fixture")
        with mock.patch.dict(store.main.__globals__, {"verified_rows": lambda path: [row]}), \
                mock.patch.object(sys, "argv", ["storefront.py", "fixture.csv", "--supplement"]), \
                mock.patch.object(sys, "stdout", stream):
            store.main()
            stream.flush()
        output = buffer.getvalue()
        records = list(store.supplement([row], ROOT / "vocabulary/evidence"))
        self.assertEqual(len(records), 2)
        self.assertEqual(output, ("[\n" + ",\n".join(json.dumps(r, ensure_ascii=False, separators=(",", ":"))
                                                    for r in records) + "\n]\n").encode("utf8"))

    def test_published_supplement_matches_documented_digest(self):
        path = ROOT / "vocabulary/evidence/expanded.json"
        digest = hashlib.sha256(path.read_text(encoding="utf8").encode("utf8")).hexdigest()
        self.assertEqual(digest, "6dfa78e11b299df1d21249be579614c2c8d1b90af3536d1742eade3f8ea8231c")
        self.assertIn(digest, (ROOT / "docs/storefront.md").read_text(encoding="utf8"))
