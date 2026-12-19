import contextlib
import io
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import gamedev  # noqa: E402


def days_ago(days):
    return (date.today() - timedelta(days=days)).isoformat()


def make_term(term_id, term, phrases, definition, **changes):
    return {
        "id": term_id,
        "term": term,
        "aliases": [],
        "phrases": phrases,
        "definition": definition,
        "implementation": "Keep a timer and clear it when the state ends.",
        "tradeoff": "Large values look wrong.",
        "related": [],
        "examples": [],
        "reviewed": days_ago(10),
        **changes,
    }


def make_game(title, **changes):
    return {
        "title": title,
        "observation": f"Something visible happens in {title}.",
        "url": "https://example.com/source",
        "reviewed": days_ago(10),
        **changes,
    }


def movement_terms():
    return [
        make_term(
            "coyote-time",
            "Coyote time",
            ["jump just after walking off a ledge", "late jump still works"],
            "A short period after leaving the ground when a jump is still accepted.",
            aliases=["ledge forgiveness"],
            related=["jump-buffering"],
            examples=["celeste"],
        ),
        make_term(
            "jump-buffering",
            "Jump buffering",
            ["press jump right before landing", "early jump press is remembered"],
            "Remembers a jump press until the character can use it.",
            aliases=["input buffer"],
            related=["coyote-time"],
            examples=["celeste"],
        ),
    ]


def combat_terms():
    return [
        make_term(
            "hitstop",
            "Hitstop",
            ["freeze briefly when a hit connects", "make the punch feel heavy"],
            "A brief pause on impact that sells weight.",
            aliases=["hit pause"],
            examples=["left-4-dead"],
        ),
        make_term(
            "i-frames",
            "Invincibility frames",
            ["cannot be hurt while rolling"],
            "A window in which damage is ignored.",
            aliases=["iframes"],
        ),
        make_term(
            "bullet-time",
            "Bullet time",
            ["everything slows down while I aim"],
            "Slows the world so the player can react.",
        ),
    ]


class DataCase(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.data = Path(folder.name) / "data"
        (self.data / "terms").mkdir(parents=True)
        self.movement, self.combat = movement_terms(), combat_terms()
        self.games = {
            "celeste": make_game("Celeste"),
            "left-4-dead": make_game("Left 4 Dead"),
        }
        self.save()

    def save(self):
        self.write("terms/movement.json", self.movement)
        self.write("terms/combat.json", self.combat)
        self.write("games.json", self.games)

    def write(self, name, value):
        text = value if isinstance(value, str) else json.dumps(value)
        (self.data / name).write_text(text, encoding="utf-8")

    def run_cli(self, *args):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            try:
                code = gamedev.main(list(args), self.data)
            except SystemExit as stop:  # argparse usage errors
                code = stop.code
        return code, out.getvalue(), err.getvalue()

    def find(self, query, *args):
        code, out, err = self.run_cli("search", query, "--json", *args)
        self.assertEqual((code, err), (0, ""))
        return json.loads(out)["results"]

    def ids(self, query, *args):
        return [result["id"] for result in self.find(query, *args)]


class SearchTests(DataCase):
    def test_descriptions_find_the_right_term_first(self):
        cases = {
            "jump just after walking off a ledge": "coyote-time",
            "I walked off the ledge and my jump didn't work": "coyote-time",
            "press jump right before landing": "jump-buffering",
            "I pressed jump just before I landed": "jump-buffering",
            "What is it called when the game freezes on a hit?": "hitstop",
        }
        for query, expected in cases.items():
            with self.subTest(query):
                self.assertEqual(self.ids(query)[:1], [expected])

    def test_names_ignore_case_spacing_and_punctuation(self):
        cases = {
            "COYOTE TIME": "coyote-time",
            "jump-buffering": "jump-buffering",
            "input buffer": "jump-buffering",
            "hit stop": "hitstop",
            "Hit-Pause": "hitstop",
            "i frames": "i-frames",
            "iframe": "i-frames",
        }
        for query, expected in cases.items():
            with self.subTest(query):
                self.assertEqual(self.ids(query)[:1], [expected])

    def test_exact_name_excludes_terms_sharing_a_common_word(self):
        self.assertEqual(self.ids("coyote time"), ["coyote-time"])

    def test_name_inside_a_longer_request_is_found(self):
        self.assertEqual(self.ids("hitstop causes multiplayer desync rollback"), ["hitstop"])

    def test_comparison_returns_both_names(self):
        self.assertEqual(set(self.ids("coyote time vs hitstop")), {"coyote-time", "hitstop"})

    def test_game_title_returns_its_terms(self):
        self.assertEqual(set(self.ids("Celeste")), {"coyote-time", "jump-buffering"})
        self.assertEqual(self.ids("what does left 4 dead do"), ["hitstop"])

    def test_one_ordinary_word_from_a_title_is_not_a_match(self):
        self.assertNotIn("hitstop", self.ids("turn left near the ledge"))
        self.assertNotIn("hitstop", self.ids("left"))

    def test_full_game_title_does_not_match_unrelated_terms(self):
        self.games["left-4-dead"]["title"] = "Jump Quest"
        self.save()
        self.assertEqual(self.ids("Jump Quest"), ["hitstop"])

    def test_no_filler(self):
        for query in ("chocolate cake recipe", "what is the", "before and after"):
            with self.subTest(query):
                self.assertEqual(self.ids(query), [])
        code, out, _ = self.run_cli("search", "chocolate cake recipe")
        self.assertEqual(code, 0)
        self.assertIn("No matching terms", out)

    def test_limit(self):
        self.assertEqual(len(self.ids("celeste", "--limit", "1")), 1)

    def test_json_has_all_fields_and_expanded_sources(self):
        result = self.find("coyote time")[0]
        source = self.movement[0]
        for field in set(source) - {"examples"}:
            self.assertEqual(result[field], source[field])
        self.assertEqual(result["examples"], [{"id": "celeste", **self.games["celeste"]}])

    def test_text_output_shows_fields_related_ids_and_source(self):
        code, out, _ = self.run_cli("search", "coyote time")
        self.assertEqual(code, 0)
        for expected in (
            "Coyote time [coyote-time]",
            "ledge forgiveness",
            "Implementation:",
            "Tradeoff:",
            "Related: jump-buffering",
            "Celeste",
            "https://example.com/source",
        ):
            self.assertIn(expected, out)

    def test_new_files_are_read_on_the_next_run(self):
        self.assertEqual(self.ids("lock on"), [])
        lock_on = make_term(
            "lock-on", "Lock-on", ["keep the camera on one enemy"], "Holds a target."
        )
        self.write("terms/camera.json", [lock_on])
        self.assertEqual(self.ids("lock on"), ["lock-on"])

    def test_bad_usage_exits_2(self):
        for args in (
            ["search", "  ?! "],
            ["search", "jump", "--limit", "0"],
            ["stale", "--days", "-1"],
            [],
        ):
            with self.subTest(args):
                self.assertEqual(self.run_cli(*args)[0], 2)


class CheckTests(DataCase):
    def assertProblem(self, *fragments):
        self.save()
        code, out, err = self.run_cli("check")
        self.assertEqual((code, out), (1, ""))
        for fragment in fragments:
            self.assertIn(fragment, err)

    def test_valid_data(self):
        code, out, err = self.run_cli("check")
        self.assertEqual((code, err), (0, ""))
        self.assertIn("5 terms and 2 games", out)

    def test_reports_all_record_problems_with_location(self):
        del self.movement[0]["definition"]
        self.movement[1]["aliases"] = "input buffer"
        self.combat[0]["phrases"] = []
        self.combat[1]["term"] = 7
        self.combat[2]["id"] = "Bullet Time"
        self.combat.append("not an object")
        self.assertProblem(
            "terms/movement.json: entry 1 (coyote-time): missing 'definition'",
            "'aliases' must be an array",
            "'phrases' needs at least one",
            "'term' must be a non-empty string",
            "'id' must be kebab-case",
            "terms/combat.json: entry 4: must be a JSON object",
        )

    def test_bad_dates(self):
        for value in ("2026-02-30", "20260101", "01/02/2026", days_ago(-5)):
            with self.subTest(value):
                self.movement[0]["reviewed"] = value
                self.games["celeste"]["reviewed"] = value
                self.assertProblem("(coyote-time): 'reviewed'", "celeste: 'reviewed'")

    def test_duplicates(self):
        self.combat[0]["id"] = "coyote-time"
        self.combat[1]["term"] = "bullet TIME"
        self.movement[1]["aliases"] = ["early jump", "Early jump"]
        self.games["celeste-2"] = make_game("celeste")
        self.assertProblem(
            "duplicate id",
            "duplicate term 'Bullet time'",
            "'aliases' repeats 'early jump'",
            "duplicate title or alias 'celeste'",
        )

    def test_alias_that_is_another_term(self):
        self.combat[0]["aliases"] = ["bullet time"]
        self.assertProblem("alias 'bullet time' is already", "(bullet-time)")

    def test_spacing_and_punctuation_cannot_hide_collisions(self):
        self.combat[0]["term"] = "Jump-buffering"
        self.combat[1]["aliases"] = ["hit-stop", "inputbuffer"]
        self.assertProblem("duplicate term", "alias 'hit-stop'", "alias 'input buffer'")

    def test_game_aliases_are_validated(self):
        for value in ("string", [None], ["  "], ["??"], ["A", "a"]):
            with self.subTest(aliases=value):
                self.games["celeste"]["aliases"] = value
                self.assertProblem("games.json: celeste:")
        self.games["celeste"]["aliases"] = ["Left4Dead"]
        self.assertProblem("duplicate title or alias", "also in celeste")

    def test_broken_links(self):
        self.movement[0]["related"] = ["missing-term", "coyote-time"]
        self.movement[0]["examples"] = ["missing-game"]
        self.assertProblem(
            "related term 'missing-term' does not exist",
            "points to itself",
            "example game 'missing-game' is not in games.json",
        )

    def test_invalid_target_does_not_cause_a_false_broken_link(self):
        del self.movement[1]["tradeoff"]
        self.save()
        _, _, err = self.run_cli("check")
        self.assertEqual(err.count("error:"), 1, err)

    def test_games(self):
        self.games["celeste"]["url"] = "http://example.com"
        self.games["left-4-dead"]["url"] = "https://[broken"
        self.games["Bad Id"] = {"title": "Bad"}
        self.assertProblem(
            "celeste: 'url' must be",
            "left-4-dead: 'url' must be",
            "Bad Id: game id must be kebab-case",
            "Bad Id: missing 'observation'",
        )

    def test_repeated_json_key_is_not_silently_dropped(self):
        game = json.dumps(make_game("Celeste"))
        self.write("games.json", f'{{"celeste": {game}, "celeste": {game}}}')
        code, _, err = self.run_cli("check")
        self.assertEqual(code, 1)
        self.assertIn("duplicate key 'celeste'", err)


class UnusableDataTests(DataCase):
    def assertFails(self, fragment):
        for args in (["search", "jump"], ["check"], ["stale"]):
            with self.subTest(args):
                code, out, err = self.run_cli(*args)
                self.assertEqual((code, out), (1, ""))
                self.assertIn(fragment, err)

    def test_missing_data(self):
        shutil.rmtree(self.data)
        self.assertFails("games.json: file not found")
        self.assertFails("no .json files found")

    def test_no_entries(self):
        self.movement, self.combat = [], []
        self.save()
        self.assertFails("contain no entries")

    def test_invalid_json(self):
        self.write("terms/combat.json", '[\n  {"id": }\n]')
        self.assertFails("terms/combat.json: invalid JSON at line 2")

    def test_wrong_top_level(self):
        self.write("terms/combat.json", {})
        self.assertFails("terms/combat.json: top level must be a JSON array")

    def test_not_utf8(self):
        (self.data / "games.json").write_bytes(b'{"a": "\xff"}')
        self.assertFails("games.json: cannot read")

    def test_search_shortens_long_error_lists(self):
        for term in self.movement + self.combat:
            term["related"] = ["missing-one", "missing-two"]
        self.save()
        _, _, err = self.run_cli("search", "jump")
        self.assertEqual(err.count("error:"), 5)
        self.assertIn("and 5 more", err)
        self.assertIn("gamedev.py check", err)


class StaleTests(DataCase):
    def test_lists_terms_and_games_oldest_first(self):
        self.movement[0]["reviewed"] = days_ago(180)
        self.movement[1]["reviewed"] = days_ago(179)
        self.games["celeste"]["reviewed"] = days_ago(400)
        self.save()
        code, out, _ = self.run_cli("stale")
        self.assertEqual(code, 0)
        self.assertIn("2 due", out)
        self.assertLess(out.index("game  celeste"), out.index("term  coyote-time"))
        self.assertNotIn("jump-buffering", out)

    def test_days_option_and_nothing_due(self):
        self.assertIn("Nothing is due", self.run_cli("stale")[1])
        self.assertIn("7 due", self.run_cli("stale", "--days", "10")[1])


class VocabularyTests(unittest.TestCase):
    """Check search against the published records as the vocabulary grows."""

    @classmethod
    def setUpClass(cls):
        cls.terms, cls.games = gamedev.load(ROOT / "data")

    def test_player_descriptions(self):
        cases = {
            "jumping a little late after running off a ledge": "coyote-time",
            "I pressed jump a moment before I hit the ground": "jump-buffering",
            "freeze briefly on a sword hit": "hitstop",
            "dodge in the middle of a sword swing": "animation-cancel",
            "I want a break between waves": "adaptive-pacing",
            "I want to keep an upgrade when I die": "metaprogression",
            "distant objects should scroll more slowly": "parallax-scrolling",
            "let me mark where the enemy is for teammates": "ping-system",
            "that attack came out of nowhere": "telegraphing",
            "I want a reason to save my dodge": "stamina",
            "camera too close to wall": "camera-collision",
            "shops too expensive": "economy-balancing",
            "coyotetime": "coyote-time",
            "doublejump": "double-jump",
            "dodgeroll": "dodge-roll",
            "apex ping": "ping-system",
            "apex gravity": "apex-gravity",
            "floaty jump": "apex-gravity",
            "my character feels like it's on ice": "deceleration",
            "controls feel unresponsive": "input-buffering",
        }
        for query, expected in cases.items():
            with self.subTest(query=query):
                matches = gamedev.search(query, self.terms, self.games, limit=1)
                self.assertEqual([t["id"] for _, t in matches], [expected])

    def test_ambiguous_jump_returns_both_timing_options(self):
        matches = gamedev.search("I swear I pressed jump. Why did I fall?",
                                 self.terms, self.games, limit=2)
        self.assertEqual({t["id"] for _, t in matches}, {"coyote-time", "jump-buffering"})

    def test_catalog_graph_covers_each_term(self):
        graph = gamedev.load_graph(ROOT / "data", self.terms)
        terms = {term["id"]: term for term in self.terms}
        self.assertEqual(set(graph["nodes"]), set(terms))
        for key, node in graph["nodes"].items():
            with self.subTest(term=key):
                self.assertTrue(node["techniques"])
                self.assertTrue(node["links"])
                references = [key] + [link["target"] for link in node["links"]]
                self.assertTrue(any(terms[ref]["examples"] for ref in references))

    def test_graph_keeps_terms_named_separately_in_comparisons(self):
        for query, expected in [
            ("landing recovery vs recovery", {"landing-recovery", "recovery"}),
            ("adaptive music vs AP", {"adaptive-music", "action-points"}),
        ]:
            with self.subTest(query=query):
                match = gamedev.resolve(query, self.terms, self.games)
                self.assertEqual(match["status"], "choices")
                self.assertTrue(expected <= {term["id"] for term in match["suggestions"]})
        self.assertEqual(gamedev._mentioned("add landing recovery", self.terms), {"landing-recovery"})

    def test_graph_preserves_the_reason_for_each_connection(self):
        graph = gamedev.load_graph(ROOT / "data", self.terms)
        cases = [
            ("slow down when I land", "landing-recovery", "requires", "planar-speed"),
            ("slow down on landing", "landing-recovery", "exception", "wall-jump"),
            ("slow down when landing", "landing-recovery", "requires", "deceleration"),
            ("pause when I hit the ground", "landing-recovery", "exception", "jump-buffering"),
            ("freeze when I hit the ground", "landing-recovery", "requires", "ground-detection"),
            ("I pause when I land", "landing-recovery", "requires", "ground-detection"),
            ("slow down when I land a hit", "slow-motion", "alternative", "hitstop"),
            ("stop players attacking again right away", "cooldown", "alternative", "recovery"),
            ("give players a breather after a big fight", "adaptive-pacing",
             "alternative", "dynamic-difficulty"),
            ("guards forget me too quickly", "last-known-position", "interacts", "state-machine"),
            ("keep some upgrades after I die", "metaprogression", "alternative", "run-upgrades"),
        ]
        for query, key, kind, target in cases:
            with self.subTest(query=query):
                match = gamedev.resolve(query, self.terms, self.games)
                self.assertEqual(match["status"], "match")
                self.assertEqual(match["term"]["id"], key)
                edges = gamedev.links_from(graph, key)
                self.assertIn((kind, target), {(e["type"], e["target"]) for e in edges})
        path = gamedev.shortest_path(graph, "landing-recovery", "input-buffering")
        self.assertEqual([(e["target"], e["prerequisite"]) for e in path],
                         [("jump-buffering", False), ("input-buffering", True)])

    def test_plan_selection_in_context(self):
        cases = {
            "I want the player to slow down when they land when jumping": "landing-recovery",
            "slow down when I land": "landing-recovery",
            "slow down on landing": "landing-recovery",
            "slow down when I land a hit": "slow-motion",
            "stop sprinting for a moment when I hit the ground": "landing-recovery",
            "tap jump a bit before landing": "jump-buffering",
            "slow motion when I land a hit": "slow-motion",
            "slow down when I land a punch": "slow-motion",
            "car slides too much when turning": "drifting",
            "freeze briefly on a sword hit": "hitstop",
            "let me dodge out of an attack": "animation-cancel",
            "rapidly change directions while sprinting": "pivot-turn",
            "camera zooms in around walls": "camera-collision",
            "bring in drums during combat": "adaptive-music",
            "guards search where they last saw me": "last-known-position",
            "give us breathing room between waves": "adaptive-pacing",
            "tell me later that I helped her": "dialogue-flags",
            "get stronger between attempts": "metaprogression",
            "point at loot for the squad": "ping-system",
        }
        for query, expected in cases.items():
            with self.subTest(query=query):
                match = gamedev.find_plan(query, self.terms, self.games)
                self.assertIsNotNone(match)
                self.assertEqual(match[1]["id"], expected)

    def test_plan_avoids_guessing_from_a_game_with_several_mechanics(self):
        for title in ("Celeste", "Hades", "The Last of Us Part II", "in Celeste", "like Hades",
                      "like Dead Cells", "like Stardew Valley"):
            with self.subTest(title=title):
                self.assertIsNone(gamedev.find_plan(title, self.terms, self.games))

    def test_scattered_words_do_not_decide_an_unrelated_request(self):
        index = gamedev.LookupIndex(self.terms, self.games)
        for query, unrelated in (
                ("Inspect the car for worn brakes", "engine-braking"),
                ("I want a castle that crumbles when a cannon hits a wall.", "glass-cannon")):
            with self.subTest(query=query):
                selected = index.resolve(query)["term"]
                self.assertNotEqual(selected and selected["id"], unrelated)
                plan = gamedev.find_plan(query, self.terms, self.games)
                self.assertNotEqual(plan and plan[1]["id"], unrelated)

    def test_weak_overlap_does_not_promote_unrelated_plan(self):
        for query in ("slow down in mud", "slow down when swimming", "slide under things",
                      "lag when I shoot online", "land a plane", "save my progress",
                      "grapple with the menu", "play a sound when I land"):
            with self.subTest(query=query):
                self.assertIsNone(gamedev.find_plan(query, self.terms, self.games))

    def test_wall_jump_does_not_borrow_another_plan(self):
        score, term = gamedev.find_plan("wall jump", self.terms, self.games)
        self.assertEqual((score, term["id"]), (100.0, "wall-jump"))
        without = [{k: v for k, v in t.items() if k != "plan"} if t is term else t for t in self.terms]
        self.assertIsNone(gamedev.find_plan("wall jump", without, self.games))

    def test_hook_swing_finds_the_traversal_choice(self):
        _, term = gamedev.find_plan("grapple hook swing", self.terms, self.games)
        self.assertEqual(term["id"], "grappling-hook")
        self.assertIn("swing", " ".join(term["plan"]["options"]))

    def test_landing_plan_covers_independent_speed_and_height_choices(self):
        _, term = gamedev.find_plan("landing recovery", self.terms, self.games)
        cases = term["plan"]["cases"]
        self.assertEqual(len(cases), 4)
        self.assertEqual({row["when"] for row in cases}, {
            f"{speed} + {height}" for speed in ("Slow", "Fast") for height in ("low", "high")
        })
        self.assertTrue({"planar-speed", "animation-blending", "state-machine",
                         "jump-buffering", "deceleration"}.issubset(term["related"]))

    def test_game_lookup_returns_linked_terms(self):
        index = gamedev.LookupIndex(self.terms, self.games)
        for key, game in self.games.items():
            with self.subTest(title=game["title"]):
                expected = {t["id"] for t in self.terms if key in t["examples"]}
                self.assertTrue(expected, "Every example game needs a linked term")
                for name in [game["title"], key, *game.get("aliases", [])]:
                    matches = index.search(name, len(self.terms))
                    self.assertEqual({t["id"] for _, t in matches}, expected, name)

    def test_title_fragment_does_not_pick_a_game_mechanic(self):
        result = gamedev.resolve("the boss part 2 is unfair", self.terms, self.games)
        self.assertIn(result["status"], {"none", "choices"})
        game = gamedev.resolve("in The Last of Us Part 2", self.terms, self.games)
        self.assertEqual(game["game"], "tlou-2")

    def test_negative_contractions_are_not_search_evidence(self):
        for query in ("I can't", "it doesn’t work", "it won't work", "it didn't work"):
            with self.subTest(query=query):
                self.assertEqual(gamedev.search(query, self.terms, self.games), [])
        results = gamedev.search("the door doesn't open", self.terms, self.games)
        self.assertEqual(results, gamedev.search("door open", self.terms, self.games))
        jump = gamedev.resolve("I can't jump after leaving a ledge", self.terms, self.games)
        self.assertEqual(jump["term"]["id"], "coyote-time")

    def test_common_short_titles(self):
        for name, term in [("Apex", "ping-system"), ("Smash", "hitstop"),
                           ("Stardew", "npc-schedule"), ("Isaac", "procedural-generation"),
                           ("Baba", "emergent-gameplay"), ("Portal", "physics-puzzle"),
                           ("Portal 2", "cooperative-play"), ("The Last of Us 2", "target-lock"),
                           ("Last of Us", "motion-capture"), ("The Last of Us", "motion-capture")]:
            with self.subTest(name=name):
                matches = gamedev.search(name, self.terms, self.games)
                self.assertIn(term, [t["id"] for _, t in matches])


class ScriptTests(DataCase):
    def test_finds_data_beside_the_script_and_pipes_unicode(self):
        self.movement[0]["tradeoff"] = "Too long → a visible air jump ☃"
        self.save()
        script = self.data.parent / "gamedev.py"
        shutil.copy(ROOT / "gamedev.py", script)
        with tempfile.TemporaryDirectory() as elsewhere:
            done = subprocess.run(
                [sys.executable, str(script), "search", "coyote time"],
                cwd=elsewhere,
                capture_output=True,
                timeout=60,
            )
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("→ a visible air jump ☃", done.stdout.decode("utf-8"))


if __name__ == "__main__":
    unittest.main()
