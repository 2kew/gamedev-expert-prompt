import contextlib
import hashlib
import io
import json
import os
import sys
import tempfile
import time
import unittest
from datetime import date, timedelta
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import gamedev  # noqa: E402
import proposals  # noqa: E402
import research  # noqa: E402

TODAY = date(2026, 12, 17)
PHRASE = "enemies politely wait their turn to attack"


def make_term(term_id, phrases, examples=()):
    return {
        "id": term_id,
        "term": term_id.replace("-", " ").capitalize(),
        "aliases": [],
        "phrases": phrases,
        "definition": f"What {term_id} means.",
        "implementation": "Keep a timer.",
        "tradeoff": "Large values look wrong.",
        "related": [],
        "examples": list(examples),
        "reviewed": "2026-12-10",
    }


def make_game(title):
    return {
        "title": title,
        "observation": "Something visible happens.",
        "url": f"https://example.com/{title.lower()}",
        "reviewed": "2026-01-01",
    }


def make_draft(**changes):
    return {
        "summary": "Adds one mechanic.",
        "games": {"sekiro": {"title": "Sekiro"}},
        "terms": [{"id": "posture-meter", "term": "Posture meter"}],
        "nodes": {"posture-meter": {}, "coyote-time": {}},
        "evidence": [],
        **changes,
    }


class ResearchCase(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name).resolve()
        self.gaps = self.root / ".local" / "gaps"
        self.proposals = self.root / ".local" / "proposals"
        self.write("data/games.json", {"celeste": make_game("Celeste"), "newgame": make_game("Newgame")})
        self.write("data/terms/movement.json", [
            make_term("coyote-time", ["jump just after leaving a ledge"], ["celeste", "newgame"]),
            make_term("double-jump", ["jump again in the air"]),
        ])
        self.write("data/terms/combat.json", [
            make_term(f"attack-{word}", [f"enemies {word} before they attack"])
            for word in ("tokens", "queue", "circle", "retreat", "shout", "kneel")
        ])

    def write(self, name, value):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        text = value if isinstance(value, str) else json.dumps(value)
        path.write_text(text, encoding="utf-8")
        return path

    def run_cli(self, *args, today=TODAY):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            try:
                code = research.main(list(args), root=self.root, today=today)
            except SystemExit as error:
                code = error.code
        return code, out.getvalue(), err.getvalue()

    def add_gap(self, phrase=PHRASE, today=TODAY):
        code, out, err = self.run_cli("gap", phrase, "--consent", today=today)
        self.assertEqual((code, err), (0, ""))
        return out.split()[-1]

    def add_baseline(self, names):
        self.write("vocabulary/action.md", (
            "# Action\n\nBaseline suggestions only. Check the fit before building.\n\n"
            "## Combat\n\n| Term | What someone might ask for |\n| --- | --- |\n"
            + "".join(f"| {name} | Show me {name}. |\n" for name in names)
        ))

    def brief(self, today=TODAY):
        code, out, err = self.run_cli("brief", today=today)
        self.assertEqual((code, err), (0, ""))
        return json.loads(out)

    def snapshot(self):
        return {
            str(path.relative_to(self.root)): path.read_bytes() if path.is_file() else None
            for path in self.root.rglob("*")
        }


class GapTests(ResearchCase):
    def test_nothing_is_saved_without_consent(self):
        for extra in ([], ["--con"]):
            with self.subTest(extra=extra):
                code, out, err = self.run_cli("gap", PHRASE, *extra)
                self.assertEqual((code, out), (2, ""))
                self.assertNotIn("politely", err)
                self.assertFalse((self.root / ".local").exists())

    def test_record_holds_only_what_the_brief_needs_and_output_hides_the_phrase(self):
        code, out, _ = self.run_cli("gap", f"  {PHRASE} ", "--consent")
        key = out.split()[-1]
        self.assertEqual((code, out), (0, f"Saved: {key}\n"))
        self.assertEqual(
            json.loads((self.gaps / f"{key}.json").read_text(encoding="utf-8")),
            {"id": key, "phrase": PHRASE, "consent": True, "recorded": "2026-12-17"},
        )

    def test_same_words_are_stored_once_and_keep_their_first_date(self):
        key = self.add_gap()
        code, out, _ = self.run_cli(
            "gap", "Enemies politely WAIT  their turn, to attack!", "--consent", today=TODAY + timedelta(days=9)
        )
        self.assertEqual((code, out), (0, f"Already saved: {key}\n"))
        self.assertEqual(len(list(self.gaps.iterdir())), 1)
        self.assertEqual(self.brief()["gaps"][0]["recorded"], "2026-12-17")
        self.assertNotEqual(self.add_gap("enemies rush me all at once"), key)

    def test_private_or_unusable_text_is_refused_without_echoing_it(self):
        refused = [
            "AKIA" + "A" * 16 + " zebra", "password zebra", "api_key=zebra", "access token zebra",
            "ask zebra@example.com about jumps", "ask @zebra about jumps", "zebra#1234 has a slow jump",
            "zebra at mail dot com", "jump like https://zebra.test/x", "jump like www.zebra",
            "jump like zebra.com/clip", "broken in zebra.cpp", "server 10.0.0.12 zebra",
            r"jump in C:\Users\zebra", "jump in c:/zebra", "jump in /home/zebra", "see ~/zebra",
            "see ../zebra", "see src/zebra/jump", "call zebra on +1 (555) 010-9999",
            "zebra sk_live_4242424242424242abcdef", "zebra\x1b[31m jump", "zebra\njump",
            "zebra\u202ejump", "zebra\u200bjump", "zebra\uff20example", "zebra " * 40, "", "  ", "?!",
        ]
        for text in refused:
            with self.subTest(text=text):
                code, out, err = self.run_cli("gap", text, "--consent")
                self.assertEqual((code, out), (2, ""))
                self.assertNotIn("zebra", err)
                self.assertFalse(self.gaps.exists())

    def test_unquoted_phrase_is_not_echoed_by_the_argument_parser(self):
        for args in (["gap", "my", "zebra", "--consent"], ["zebra"], ["gap", "jump", "--zebra"]):
            with self.subTest(args=args):
                code, out, err = self.run_cli(*args)
                self.assertEqual((code, out), (2, ""))
                self.assertNotIn("zebra", err)

    def test_ordinary_descriptions_are_accepted(self):
        for text in (
            "jump and/or dash resets when I hit 3 enemies", "wait... then I don't fall?",
            "freeze for 0.5s at 60 fps, 100% of the time", "ジャンプした後にゆっくり落ちる感じ" * 3,
            "the red dot on the map", "x" * research.MAX_PHRASE,
        ):
            with self.subTest(text=text):
                self.add_gap(text)
        self.assertEqual(len(self.brief()["gaps"]), 6)

    def test_forget_deletes_only_the_named_record(self):
        key, other = self.add_gap(), self.add_gap("my dash feels sticky")
        self.assertEqual(self.run_cli("forget", key)[:2], (0, f"Deleted: {key}\n"))
        self.assertEqual([path.stem for path in self.gaps.iterdir()], [other])
        self.assertEqual(self.run_cli("forget", key)[0], 1)

    def test_forget_accepts_ids_only(self):
        self.add_gap()
        before = self.snapshot()
        for value in ("../../data/games", "*", "", "g-", "G-0123456789AB", "g-0123456789ab.json"):
            with self.subTest(value=value):
                self.assertEqual(self.run_cli("forget", value)[0], 2)
        self.assertEqual(self.snapshot(), before)

    def test_damaged_record_can_be_replaced_or_forgotten(self):
        key = self.add_gap()
        path = self.write(f".local/gaps/{key}.json", "{")
        self.assertIn(key, " ".join(self.brief()["problems"]))
        self.add_gap()
        self.assertEqual(len(self.brief()["gaps"]), 1)
        path.write_text("{", encoding="utf-8")
        self.assertEqual(self.run_cli("forget", key)[0], 0)

    def test_file_error_does_not_reveal_the_path(self):
        error = PermissionError(13, "Permission denied", str(self.root / "zebra"))
        with mock.patch.object(Path, "write_text", side_effect=error):
            code, _, err = self.run_cli("gap", PHRASE, "--consent")
        self.assertEqual((code, err), (1, "error: file access failed: Permission denied\n"))


class GapBriefTests(ResearchCase):
    def test_old_gaps_stay_listed_first_with_nearest_terms(self):
        fresh = self.add_gap("enemies shout before they attack")
        old = self.add_gap("zzyzx", today=TODAY - timedelta(days=400))
        gaps = self.brief()["gaps"]
        self.assertEqual([gap["id"] for gap in gaps], [old, fresh])
        self.assertEqual([(gap["age_days"], gap["stale"]) for gap in gaps], [(400, True), (0, False)])
        self.assertEqual(gaps[0]["nearest_terms"], [])
        self.assertEqual(gaps[1]["nearest_terms"][0], "attack-shout")
        self.assertLessEqual(len(gaps[1]["nearest_terms"]), research.NEAREST_TERMS)

    def test_records_that_bypassed_the_safeguards_are_not_shown(self):
        good = {"phrase": "my dash feels sticky", "consent": True, "recorded": "2026-12-01"}
        bad = [{**good, "consent": False}, {**good, "consent": 1}, {**good, "phrase": "mail zebra@example.com"},
               {**good, "phrase": 5}, {**good, "recorded": "soon"}, {**good, "recorded": None}, {}, []]
        for record in bad:
            with self.subTest(record=record):
                key = research.gap_id(str(record.get("phrase")) if record else "x")
                path = self.write(f".local/gaps/{key}.json", record)
                brief = self.brief()
                self.assertEqual(brief["gaps"], [])
                self.assertIn(key, brief["problems"][0])
                self.assertNotIn("zebra", json.dumps(brief))
                path.unlink()
        self.write(".local/gaps/zebra.json", good)
        self.assertEqual(self.brief()["gaps"], [])
        self.assertNotIn("zebra", json.dumps(self.brief()))


class ProposalTests(ResearchCase):
    def record_review(self, name, verdict):
        self.write("data/graph.json", {"nodes": {}, "techniques": {}, "reviewed": TODAY.isoformat()})
        self.write(f".local/proposals/{name}.json.review.json", {
            "verdict": verdict, "reviewed_at": TODAY.isoformat(), "note": "Fixture",
            "proposal_sha256": hashlib.sha256((self.proposals / f"{name}.json").read_bytes()).hexdigest(),
            "data_sha256": proposals._data_digest(proposals._snapshot(self.root / "data")),
        })

    def test_proposals_are_grouped_by_verdict(self):
        for name in ("waiting", "good", "bad", "odd"):
            self.write(f".local/proposals/{name}.json", make_draft())
        self.record_review("good", "approve")
        self.record_review("bad", "reject")
        self.write(".local/proposals/odd.json.review.json", {"verdict": "approve"})
        stamp = TODAY - timedelta(days=90)
        seconds = time.mktime(stamp.timetuple()) + 3600
        os.utime(self.proposals / "waiting.json", (seconds, seconds))

        brief = self.brief()
        ids = {status: [entry["id"] for entry in entries] for status, entries in brief["proposals"].items()}
        self.assertEqual(ids, {"pending": ["odd", "waiting"], "approved": ["good"], "rejected": ["bad"]})
        self.assertEqual(brief["proposals"]["pending"][1], {
            "id": "waiting", "age_days": 90, "malformed": False, "games": {"sekiro": "Sekiro"},
            "terms": {"posture-meter": "Posture meter"}, "updates": ["coyote-time"],
        })
        self.assertEqual(len(brief["problems"]), 1)
        self.assertNotIn("Adds one mechanic", json.dumps(brief))

    def test_baseline_skips_catalog_and_draft_names_ids_and_aliases_in_every_review_state(self):
        self.write("data/terms/defense.json", [
            dict(make_term("parry-window", ["block at the right moment"]), term="Parry", aliases=["Timed block"]),
        ])
        self.write(".local/proposals/waiting.json", make_draft(
            terms=[{"id": "guard-break", "term": "Broken guard", "aliases": ["Stagger", "private alias"]}],
            extend={"coyote-time": {"aliases": ["Edge grace"]}},
        ))
        self.write(".local/proposals/good.json", make_draft())
        self.write(".local/proposals/bad.json", make_draft(terms=[{"id": "stun", "term": "Hit stun"}]))
        self.record_review("good", "approve")
        self.record_review("bad", "reject")
        self.add_gap()
        self.add_baseline([
            "Parry window", "PARRY", "Timed-block", "Guard Break", "broken-guard", "Stagger",
            "Edge grace", "PostureMeter", "Hitstun", "Riposte",
        ])
        brief = self.brief()
        self.assertEqual(brief["problems"], [])
        self.assertNotIn("private alias", json.dumps(brief))
        self.assertEqual(brief["focus"]["baseline_candidates"], [{
            "term": "Riposte", "topic": "Combat", "request": "Show me Riposte.", "source": "vocabulary/action.md",
        }])

    def test_rejected_update_ids_also_block_baseline_suggestions(self):
        self.write(".local/proposals/bad.json", make_draft(
            terms=[], nodes={"guard-break": {}}, extend={"cost-meter": {}},
        ))
        self.record_review("bad", "reject")
        self.add_baseline(["Guard Break", "Cost Meter", "Riposte"])
        rows = self.brief()["focus"]["baseline_candidates"]
        self.assertEqual([row["term"] for row in rows], ["Riposte"])

    def test_review_counts_only_for_the_version_it_covered(self):
        self.write(".local/proposals/a.json", make_draft())
        self.record_review("a", "reject")
        self.assertEqual(len(self.brief()["proposals"]["rejected"]), 1)
        self.write(".local/proposals/a.json", make_draft(summary="Revised."))
        brief = self.brief()
        self.assertEqual((len(brief["proposals"]["pending"]), len(brief["proposals"]["rejected"])), (1, 0))
        self.assertIn("changed after its review", brief["problems"][0])

    def test_changed_catalog_invalidates_review_and_private_filenames_are_ignored(self):
        self.write(".local/proposals/a.json", make_draft())
        self.record_review("a", "approve")
        self.write(".local/proposals/b.json", make_draft(summary="Another draft."))
        self.record_review("b", "reject")
        self.write(".local/proposals/private@example.com.json", make_draft())
        self.write("data/terms/another.json", [make_term("another", ["another idea"])])
        brief = self.brief()
        self.assertEqual([p["id"] for p in brief["proposals"]["pending"]], ["a"])
        self.assertEqual([p["id"] for p in brief["proposals"]["rejected"]], ["b"])
        self.assertNotIn("private@", json.dumps(brief))

    def test_malformed_drafts_are_reported_and_usable_names_are_kept(self):
        drafts = {
            "cut": '{"games": {', "deep": "[" * 200_000, "list": [], "empty": {}, "number": "9" * 5000,
            "types": make_draft(games=[], terms={}, nodes=None, extend=3),
            "partial": make_draft(
                games={"sekiro": None, "../x": {"title": "Odd"}, "doom": {"title": ["no"]}},
                terms=[7, None, {"id": ["x"], "term": "Guard  break\n" + "y" * 500}, {"id": "parry-window"}],
            ),
            "surrogate": '{"games": {"a": {"title": "\\ud800"}}}',
        }
        for name, draft in drafts.items():
            self.write(f".local/proposals/{name}.json", draft)
        (self.proposals / "binary.json").write_bytes(b"\xff\xfe\x00")
        (self.proposals / "folder.json").mkdir()
        self.write(".local/proposals/huge.json", " " * (research.MAX_FILE_BYTES + 1) + "{}")

        brief = self.brief()
        pending = {entry["id"]: entry for entry in brief["proposals"]["pending"]}
        self.assertEqual(set(pending), {*drafts, "binary", "folder", "huge"})
        self.assertTrue(all(entry["malformed"] for entry in pending.values()))
        self.assertEqual(len(brief["problems"]), len(pending))
        partial = pending["partial"]
        self.assertEqual(partial["games"], {"sekiro": "sekiro", "Odd": "Odd", "doom": "doom"})
        self.assertEqual(partial["terms"]["parry-window"], "parry-window")
        self.assertTrue(all(len(name) <= research.MAX_NAME and "\n" not in name for name in partial["terms"]))

    def outside_file(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        target = Path(folder.name).resolve() / "g-0123456789ab.json"
        target.write_text(json.dumps(make_draft(games={"zebra": {"title": "Zebra"}})), encoding="utf-8")
        return target

    def test_linked_files_are_not_followed(self):
        target = self.outside_file()
        self.proposals.mkdir(parents=True)
        try:
            (self.proposals / "linked.json").symlink_to(target)
        except OSError:
            self.skipTest("this account cannot create symbolic links")
        self.assertNotIn("zebra", json.dumps(self.brief()).lower())

    def test_linked_baseline_is_skipped(self):
        self.add_baseline(["zebra"])
        folder = self.root / "vocabulary"
        target = self.root / "fixture"
        folder.rename(target)
        if sys.platform == "win32":
            import _winapi
            _winapi.CreateJunction(str(target), str(folder))
        else:
            folder.symlink_to(target, target_is_directory=True)
        self.addCleanup(folder.rmdir if sys.platform == "win32" else folder.unlink)
        brief = self.brief()
        self.assertEqual(brief["focus"]["baseline_candidates"], [])
        self.assertIn("linked", brief["problems"][0])
        self.assertNotIn("zebra", json.dumps(brief))

    def test_linked_folder_is_refused(self):
        target = self.outside_file()
        before = target.read_bytes()
        self.gaps.parent.mkdir()
        if sys.platform == "win32":  # Junctions need no special permission, unlike symbolic links.
            import _winapi
            _winapi.CreateJunction(str(target.parent), str(self.gaps))
        else:
            self.gaps.symlink_to(target.parent, target_is_directory=True)
        self.addCleanup(self.gaps.rmdir if sys.platform == "win32" else self.gaps.unlink)
        for args in (("brief",), ("gap", PHRASE, "--consent"), ("forget", target.stem)):
            with self.subTest(args=args):
                self.assertEqual(self.run_cli(*args)[0], 1)
        self.assertEqual(list(target.parent.iterdir()), [target])
        self.assertEqual(target.read_bytes(), before)


class RotationTests(ResearchCase):
    def weeks(self, count):
        return [self.brief(TODAY + timedelta(weeks=n)) for n in range(count)]

    def test_empty_queue_still_gives_a_focus_and_current_counts(self):
        brief = self.brief()
        self.assertEqual(brief["gaps"], [])
        self.assertIn(brief["focus"]["genre"], research.GENRES)
        self.assertEqual(brief["focus"]["baseline_candidates"], [])
        self.assertEqual(brief["problems"], [])
        self.assertEqual(brief["focus"]["games_without_genre_mapping"], ["newgame"])
        catalog = brief["catalog"]
        self.assertEqual((catalog["games"], catalog["terms"], catalog["terms_missing_game_example"]), (2, 8, 7))
        self.assertEqual(
            catalog["topics"]["movement"],
            {"terms": 2, "with_game_example": 1, "missing_game_example": ["double-jump"]},
        )
        self.assertEqual(catalog["overdue_reviews"], {
            "count": 2,
            "oldest": [{"record": f"game:{key}", "reviewed": "2026-01-01"} for key in ("celeste", "newgame")],
        })

    def test_focus_is_stable_within_a_week_and_covers_every_genre_in_both_eras(self):
        monday = TODAY - timedelta(days=TODAY.weekday())
        focuses = [self.brief(monday + timedelta(days=day))["focus"] for day in range(8)]
        self.assertTrue(all(focus == focuses[0] for focus in focuses[:7]))
        self.assertNotEqual(focuses[7], focuses[0])

        topics = {"t": {"missing_game_example": ["a"]}}
        for genres in (research.GENRES, {"a": (), "b": ()}, {"a": (), "b": (), "c": ()}, {"a": ("x", "y")}):
            with self.subTest(size=len(genres)), mock.patch.object(research, "GENRES", genres):
                games = ("x", "y")
                seen = [research._focus(games, topics, week, TODAY) for week in range(100, 100 + 4 * len(genres))]
                self.assertEqual(
                    {(focus["genre"], focus["era"]) for focus in seen},
                    {(genre, era) for genre in genres for era in ("older", "new")},
                )

    def test_well_covered_genres_leave_the_rotation(self):
        with mock.patch.object(research, "GENRES", {"full": ("x", "y"), "thin": ("x",), "none": ()}):
            genres = {research._focus(("x", "y"), {}, week, TODAY)["genre"] for week in range(12)}
        self.assertEqual(genres, {"thin", "none"})

    def test_every_term_without_an_example_gets_a_turn(self):
        seen = [brief["focus"]["terms_needing_game_example"] for brief in self.weeks(2)]
        self.assertTrue(all(len(terms) == research.FOCUS_TERMS for terms in seen))
        self.assertEqual(len(set(seen[0] + seen[1])), 7)

    def test_baseline_shortlist_rotates_on_monday_without_saving_anything(self):
        names = [f"Lead {i}" for i in range(7)]
        self.add_baseline(names)
        before = self.snapshot()
        monday = date(2026, 12, 28)
        first = self.brief(monday)
        self.assertIn("unverified research leads", first["notice"])
        self.assertEqual(first["focus"], self.brief(monday + timedelta(days=6))["focus"])
        batches = [
            [row["term"] for row in self.brief(monday + timedelta(weeks=w))["focus"]["baseline_candidates"]]
            for w in range(3)
        ]
        self.assertTrue(all(len(batch) == 3 for batch in batches))
        self.assertEqual(len(set(batches[0] + batches[1])), 6)
        self.assertEqual(set().union(*batches), set(names))
        self.assertEqual(self.snapshot(), before)

    def test_malformed_baseline_keeps_triage_available_without_echoing_bad_rows(self):
        self.add_gap()
        self.add_baseline(["zebra", "zebra"])
        brief = self.brief()
        self.assertEqual(len(brief["gaps"]), 1)
        self.assertEqual(brief["focus"]["baseline_candidates"], [])
        self.assertIn("vocabulary.py check", brief["problems"][0])
        self.assertNotIn("zebra", json.dumps(brief))

    def test_first_week_flags_and_bounded_source_checks(self):
        self.write("data/games.json", {
            key: make_game(key.capitalize()) for key in ["celeste", "newgame", *(f"g{n}" for n in range(20))]
        })
        for day, month, quarter, size in (
            ("2026-12-07", True, False, 5), ("2026-12-08", True, False, 5),
            ("2026-12-14", False, False, 3), ("2027-01-01", False, False, 3),
            ("2027-01-04", True, True, 8), ("2027-01-10", True, True, 8),
            ("2027-01-11", False, False, 3), ("2027-04-11", True, True, 8),
        ):
            with self.subTest(day=day):
                brief = self.brief(date.fromisoformat(day))
                self.assertEqual((brief["first_week_of_month"], brief["first_week_of_quarter"]), (month, quarter))
                self.assertEqual(len(brief["source_checks"]), size)
        checked = {source["url"] for brief in self.weeks(8) for source in brief["source_checks"]}
        self.assertEqual(len(checked), 22)

    def test_delayed_run_uses_mondays_checks_even_across_new_year(self):
        for monday in (date(2026, 12, 28), date(2027, 1, 4)):
            first = self.brief(monday)
            for offset in range(1, 7):
                later = self.brief(monday + timedelta(days=offset))
                for field in ("week_of", "first_week_of_month", "first_week_of_quarter", "focus", "source_checks"):
                    self.assertEqual(first[field], later[field], (later["date"], field))

    def test_small_catalog_never_repeats_a_source(self):
        urls = [source["url"] for source in self.brief(date(2027, 1, 1))["source_checks"]]
        self.assertEqual(len(urls), 2)
        self.assertEqual(len(set(urls)), 2)


class SafetyTests(ResearchCase):
    def test_brief_changes_nothing(self):
        before = self.snapshot()
        self.brief()
        self.assertEqual(self.snapshot(), before)
        self.add_gap()
        self.write(".local/proposals/a.json", make_draft())
        before = self.snapshot()
        self.brief()
        self.assertEqual(self.snapshot(), before)

    def test_gap_commands_leave_the_catalog_alone(self):
        before = {name: data for name, data in self.snapshot().items() if name.startswith("data")}
        self.run_cli("forget", self.add_gap())
        self.assertEqual({n: d for n, d in self.snapshot().items() if n.startswith("data")}, before)

    def test_broken_catalog_stops_the_brief_but_not_the_queue(self):
        self.write("data/games.json", "{")
        code, out, err = self.run_cli("brief")
        self.assertEqual((code, out), (1, ""))
        self.assertIn("gamedev.py check", err)
        self.assertNotIn(str(self.root), err)
        self.add_gap()

    def test_real_catalog_produces_a_brief(self):
        terms, games = gamedev.load(ROOT / "data")
        self.write("data/games.json", (ROOT / "data/games.json").read_text(encoding="utf-8"))
        self.write("data/graph.json", (ROOT / "data/graph.json").read_text(encoding="utf-8"))
        for path in (self.root / "data/terms").iterdir():
            path.unlink()
        for path in (ROOT / "data/terms").glob("*.json"):
            self.write(f"data/terms/{path.name}", path.read_text(encoding="utf-8"))
        brief = self.brief()
        self.assertEqual((brief["catalog"]["games"], brief["catalog"]["terms"]), (len(games), len(terms)))
        self.assertEqual(len(brief["source_checks"]), research.SOURCE_CHECKS["weekly"])


if __name__ == "__main__":
    unittest.main()
