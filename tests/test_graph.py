"""Tests for the optional knowledge graph. Fixtures only: no published record is assumed."""

import json
import unittest

import gamedev
from test_gamedev import DataCase, days_ago, make_term
from test_plans import make_plan


def link(kind, target, why=None):
    return {"type": kind, "target": target, "why": why or f"Reason for {kind} {target}."}


def node(*links, techniques=(), intent="Make it feel right.", tests=("Try it once.",)):
    return {
        "intent": intent,
        "links": list(links),
        "techniques": list(techniques),
        "tests": list(tests),
    }


def technique(title):
    return {
        "title": title,
        "engines": {
            engine: {"advice": f"{title} in {engine}.", "url": f"https://example.com/{engine}"}
            for engine in gamedev.ENGINES
        },
    }


class GraphCase(DataCase):
    """coyote-time -> state-machine -> i-frames, with a cycle and an island."""

    def setUp(self):
        super().setUp()
        self.movement[0]["related"] = ["jump-buffering", "bullet-time"]
        self.movement[0]["plan"] = make_plan()
        self.movement.append(
            make_term("state-machine", "State machine", ["keep track of what the player is doing"],
                      "Allows one named state at a time.")
        )
        self.graph = {
            "reviewed": days_ago(10),
            "nodes": {
                "coyote-time": node(
                    link("interacts", "hitstop"),
                    link("alternative", "jump-buffering"),
                    link("exception", "bullet-time"),
                    link("requires", "state-machine"),
                    techniques=["grace-timer"],
                    intent="Forgive a late jump.",
                    tests=["Walk off and jump late.", "Jump twice and expect one jump."],
                ),
                "jump-buffering": node(link("alternative", "coyote-time")),
                "state-machine": node(link("interacts", "i-frames"), link("interacts", "coyote-time")),
                "hitstop": node(),
                "i-frames": node(),
                "bullet-time": node(link("requires", "coyote-time")),
            },
            "techniques": {"grace-timer": technique("Grace timer")},
        }
        self.save()

    def save(self):
        super().save()
        if hasattr(self, "graph"):
            self.write("graph.json", self.graph)

    def graph_json(self, query, *args):
        code, out, err = self.run_cli("graph", query, "--json", *args)
        self.assertEqual((code, err), (0, ""))
        return json.loads(out)

    def graph_text(self, query, *args):
        code, out, err = self.run_cli("graph", query, *args)
        self.assertEqual((code, err), (0, ""))
        return out


class RootTests(GraphCase):
    def test_exact_names_pick_the_root(self):
        for query in ("coyote-time", "COYOTE TIME", "Ledge forgiveness"):
            with self.subTest(query):
                output = self.graph_json(query)
                self.assertEqual((output["status"], output["root"]["id"]), ("exact", "coyote-time"))

    def test_clear_description_is_marked_as_a_word_match(self):
        query = "jump just after walking off a ledge"
        output = self.graph_json(query)
        self.assertEqual((output["status"], output["root"]["id"]), ("match", "coyote-time"))
        self.assertIn("Suggested by word match", self.graph_text(query))
        self.assertNotIn("Suggested by word match", self.graph_text("coyote time"))

    def test_weak_or_ambiguous_queries_offer_choices(self):
        for query in ("jump", "coyote time vs hitstop", "freeze the ledge"):
            with self.subTest(query):
                output = self.graph_json(query)
                self.assertEqual((output["status"], output["root"]), ("choices", None))
                self.assertEqual((output["nodes"], output["edges"]), ([], []))
                self.assertGreater(len(output["suggestions"]), 0)
                out = self.graph_text(query)
                self.assertIn("No single clear match", out)
                self.assertIn(f"graph {output['suggestions'][0]['id']}", out)
                self.assertNotIn("Plan available", out)

    def test_close_runner_up_is_ambiguous(self):
        twin = make_term("edge-hop", "Edge hop", ["jump just after walking off a ledge"],
                         "Another rule for the same moment.")
        self.movement.append(twin)
        self.save()
        output = self.graph_json("jump just after walking off a ledge")
        self.assertEqual(output["status"], "choices")
        self.assertEqual({s["id"] for s in output["suggestions"][:2]}, {"coyote-time", "edge-hop"})

    def add_twin(self, *phrases):
        """Add a term whose other phrases use the same words as the coyote time ones."""
        self.movement.append(make_term("edge-hop", "Edge hop", list(phrases),
                                       "Another rule for the same moment."))
        self.save()

    def test_complete_phrase_beats_a_close_runner_up(self):
        self.movement[0]["phrases"].append("slow down when I land")
        self.add_twin("slow down when I land a hit")
        for query in ("slow down when I land", "Slow down on landing!", "slow down when I'm landing"):
            with self.subTest(query):
                ranked = gamedev.search(query, self.movement + self.combat, self.games)
                self.assertGreater(ranked[1][0], ranked[0][0] * gamedev.AMBIGUOUS_SHARE)
                output = self.graph_json(query)
                self.assertEqual((output["status"], output["root"]["id"]), ("match", "coyote-time"))
                self.assertIn("Check that the definition fits", self.graph_text(query))
        self.assertEqual(self.graph_json("slow down when I land a hit")["root"]["id"], "edge-hop")

    def test_nearly_complete_phrase_is_still_ambiguous(self):
        self.movement[0]["phrases"].append("slow down when I land")
        self.add_twin("slow down when I land a hit")
        for query in ("don't slow down when I land", "slow down before I land", "slow land"):
            with self.subTest(query):
                self.assertEqual(self.graph_json(query)["status"], "choices")

    def test_phrase_key_keeps_words_that_change_the_meaning(self):
        for one, other in (("freeze when I hit", "freeze when hit"),
                           ("jump from a wall", "jump to a wall"),
                           ("slow them down", "slow me down"),
                           ("jump then dash", "dash then jump")):
            with self.subTest(one):
                self.assertNotEqual(gamedev._phrase_key(one), gamedev._phrase_key(other))

    def test_shared_phrase_offers_every_owner(self):
        # The ranking alone would pick Edge hop, because its name is also in the query.
        self.movement[0]["phrases"].append("edge hop on landing")
        self.add_twin("edge hop when I land")
        output = self.graph_json("edge hop on landing")
        self.assertEqual((output["status"], output["root"]), ("choices", None))
        self.assertEqual({s["id"] for s in output["suggestions"][:2]}, {"coyote-time", "edge-hop"})

    def test_phrase_naming_two_terms_offers_choices(self):
        self.movement[0]["phrases"].append("coyote time during hitstop")
        self.save()
        output = self.graph_json("coyote time during hitstop")
        self.assertEqual(output["status"], "choices")
        self.assertLessEqual({"coyote-time", "hitstop"}, {s["id"] for s in output["suggestions"]})

    def test_names_and_games_come_before_phrases(self):
        self.movement[1]["phrases"] += ["hitstop", "celeste"]
        self.save()
        self.assertEqual(self.graph_json("hitstop")["root"]["id"], "hitstop")
        self.assertEqual(self.graph_json("celeste")["status"], "game")

    def test_game_names_list_linked_terms(self):
        self.games["celeste"]["aliases"] = ["Madeline game"]
        self.save()
        for query in ("Celeste", "like Celeste", "madeline game"):
            with self.subTest(query):
                output = self.graph_json(query)
                self.assertEqual((output["status"], output["root"]), ("game", None))
                self.assertEqual(output["game"], {"id": "celeste", **self.games["celeste"]})
                self.assertEqual([s["id"] for s in output["suggestions"]],
                                 ["coyote-time", "jump-buffering"])
        out = self.graph_text("Celeste")
        self.assertIn("Something visible happens in Celeste.", out)
        self.assertIn("https://example.com/source", out)

    def test_no_match(self):
        output = self.graph_json("chocolate cake recipe")
        self.assertEqual((output["status"], output["root"], output["suggestions"]),
                         ("none", None, []))
        self.assertIn("No matching terms", self.graph_text("chocolate cake recipe"))


class ContentTests(GraphCase):
    def test_json_root_has_the_whole_record(self):
        output = self.graph_json("coyote time")
        self.assertEqual(set(output), {"query", "status", "depth", "engine", "graph_reviewed",
                                       "root", "nodes", "edges", "game", "suggestions"})
        root = output["root"]
        for field in ("definition", "implementation", "tradeoff", "plan"):
            self.assertEqual(root[field], self.movement[0][field])
        self.assertEqual(root["intent"], "Forgive a late jump.")
        self.assertEqual(root["tests"], self.graph["nodes"]["coyote-time"]["tests"])
        self.assertEqual(root["examples"], [{"id": "celeste", **self.games["celeste"]}])
        (found,) = root["techniques"]
        self.assertEqual((found["id"], found["proposal"]), ("grace-timer", True))
        self.assertEqual(found["engines"], self.graph["techniques"]["grace-timer"]["engines"])

    def test_engine_filter(self):
        output = self.graph_json("coyote time", "--engine", "Godot")
        self.assertEqual(output["engine"], "godot")
        self.assertEqual(set(output["root"]["techniques"][0]["engines"]), {"godot"})
        out = self.graph_text("coyote time", "--engine", "godot")
        self.assertIn("Proposed techniques", out)
        self.assertIn("Godot: Grace timer in godot.", out)
        self.assertIn("https://example.com/godot", out)
        self.assertNotIn("unity", out.lower())
        self.assertIn("No engine techniques", self.graph_text("hitstop", "--engine", "unity"))

    def test_text_order_and_labels(self):
        out = self.graph_text("coyote time")
        position = 0
        for expected in (
            "Coyote time [coyote-time]",
            "Intent: Forgive a late jump.",
            "Definition:",
            "Needs first (prerequisites):",
            "- State machine [state-machine]: Reason for requires",
            "Exceptions to handle:",
            "- Bullet time [bullet-time]",
            "Or choose instead (optional):",
            "- Jump buffering [jump-buffering]",
            "Also affects (optional):",
            "- Hitstop [hitstop]",
            "Implementation idea:",
            "Tradeoff:",
            "- Grace timer",
            "- Walk off and jump late.",
            "Seen in Celeste:",
            "https://example.com/source",
            "python gamedev.py plan coyote-time",
        ):
            self.assertIn(expected, out[position:])
            position = out.index(expected, position)

    def test_related_terms_are_neutral_and_never_followed(self):
        self.movement[0]["related"] = ["jump-buffering", "i-frames"]
        self.save()
        output = self.graph_json("coyote time")
        # Jump buffering already has a stated link, so only the unexplained one remains.
        self.assertEqual([r["id"] for r in output["root"]["also_related"]], ["i-frames"])
        self.assertNotIn("i-frames", [edge["target"] for edge in output["edges"]])
        self.assertIn("no outgoing graph link: Invincibility", self.graph_text("coyote time"))

    def test_neighbours_carry_their_own_examples(self):
        output = self.graph_json("state machine", "--depth", "2")
        self.assertEqual(output["root"]["examples"], [])
        found = {n["id"]: [game["id"] for game in n["examples"]] for n in output["nodes"]}
        self.assertEqual(found, {"i-frames": [], "coyote-time": ["celeste"], "bullet-time": [],
                                 "jump-buffering": ["celeste"], "hitstop": ["left-4-dead"]})
        (example,) = next(n for n in output["nodes"] if n["id"] == "hitstop")["examples"]
        self.assertEqual(example, {"id": "left-4-dead", **self.games["left-4-dead"]})

    def test_term_without_examples_borrows_one_labelled_reference(self):
        out = " ".join(self.graph_text("state machine").split())
        self.assertIn("No game example is recorded for State machine itself.", out)
        self.assertIn("Context from a linked term, Coyote time [coyote-time] "
                      "(State machine interacts with Coyote time):", out)
        self.assertIn("Celeste illustrates Coyote time. "
                      "Something visible happens in Celeste.", out)
        self.assertEqual(out.count("https://example.com/source"), 1)
        self.assertNotIn("Seen in", out)

    def test_borrowed_reference_can_come_from_an_incoming_link(self):
        self.graph["nodes"]["hitstop"] = node(link("requires", "i-frames"))
        self.save()
        out = " ".join(self.graph_text("i-frames").split())
        self.assertIn("(Hitstop requires Invincibility frames):", out)
        self.assertIn("Left 4 Dead illustrates Hitstop.", out)

    def test_missing_examples_are_stated_when_no_direct_neighbour_has_one(self):
        # Coyote time has an example, but it is two links away.
        out = self.graph_text("i-frames")
        self.assertIn("No game example is recorded for Invincibility frames itself.", out)
        self.assertIn("No directly linked term has one either.", out)
        self.assertNotIn("illustrates", out)

    def test_own_example_is_never_mixed_with_a_borrowed_one(self):
        out = self.graph_text("coyote time")
        self.assertIn("Seen in Celeste:", out)
        self.assertNotIn("illustrates", out)
        self.assertNotIn("No game example", out)

    def test_term_without_a_node_still_works(self):
        del self.graph["nodes"]["coyote-time"]
        self.save()
        root = self.graph_json("coyote time")["root"]
        self.assertEqual((root["intent"], root["techniques"], root["tests"]), (None, [], []))
        self.assertIn("no graph entry yet", self.graph_text("coyote time"))


class TraversalTests(GraphCase):
    def edges(self, depth):
        output = self.graph_json("coyote time", "--depth", str(depth))
        return output, [(e["depth"], e["source"], e["type"], e["target"]) for e in output["edges"]]

    def test_default_depth_is_direct_links_in_priority_order(self):
        output = self.graph_json("coyote time")
        self.assertEqual(output["depth"], 1)
        self.assertEqual([(e["type"], e["target"], e["prerequisite"]) for e in output["edges"]], [
            ("requires", "state-machine", True),
            ("exception", "bullet-time", False),
            ("alternative", "jump-buffering", False),
            ("interacts", "hitstop", False),
        ])
        self.assertEqual(output["edges"][0]["why"], "Reason for requires state-machine.")

    def test_deeper_edges_keep_their_own_source_and_cycles_end(self):
        output, edges = self.edges(2)
        self.assertEqual(edges[4:], [
            (2, "state-machine", "interacts", "i-frames"),
            (2, "state-machine", "interacts", "coyote-time"),
            (2, "bullet-time", "requires", "coyote-time"),
            (2, "jump-buffering", "alternative", "coyote-time"),
        ])
        self.assertEqual([(n["id"], n["depth"]) for n in output["nodes"]], [
            ("state-machine", 1), ("bullet-time", 1), ("jump-buffering", 1), ("hitstop", 1),
            ("i-frames", 2),
        ])
        self.assertEqual(self.edges(3)[1], edges)

    def test_text_attributes_deeper_links_to_their_source(self):
        out = self.graph_text("coyote time", "--depth", "2")
        further = out[out.index("Further links"):]
        self.assertIn("each from its own starting term", " ".join(further.split()))
        self.assertIn("State machine [state-machine]\n", further)
        self.assertNotIn("Further links", self.graph_text("coyote time"))

    def test_output_is_deterministic(self):
        first = self.run_cli("graph", "coyote time", "--depth", "3", "--json")
        self.assertEqual(first, self.run_cli("graph", "coyote time", "--depth", "3", "--json"))


class PathTests(GraphCase):
    def test_shortest_path_has_a_reason_per_hop(self):
        output = self.graph_json("coyote time", "--to", "i-frames")
        self.assertEqual([(e["source"], e["type"], e["target"]) for e in output["path"]], [
            ("coyote-time", "requires", "state-machine"),
            ("state-machine", "interacts", "i-frames"),
        ])
        self.assertIsNone(output["reverse_path"])
        out = " ".join(self.graph_text("coyote time", "--to", "i-frames").split())
        self.assertIn("requires State machine [state-machine]: Reason for requires", out)
        self.assertIn("not claimed to depend on each other", out)

    def test_direct_link_beats_a_longer_chain(self):
        self.graph["nodes"]["coyote-time"]["links"].append(link("interacts", "i-frames"))
        self.save()
        self.assertEqual(len(self.graph_json("coyote time", "--to", "i-frames")["path"]), 1)

    def test_unreachable_shows_the_other_direction(self):
        output = self.graph_json("i-frames", "--to", "coyote time")
        self.assertIsNone(output["path"])
        self.assertEqual(len(output["reverse_path"]), 2)
        out = self.graph_text("i-frames", "--to", "coyote time")
        self.assertIn("No path from", out)
        self.assertIn("a path the other way", out)

    def test_unreachable_both_ways(self):
        output = self.graph_json("hitstop", "--to", "i-frames")
        self.assertEqual((output["path"], output["reverse_path"]), (None, None))
        self.assertIn("not linked the other way", self.graph_text("hitstop", "--to", "i-frames"))

    def test_same_term_is_an_empty_path(self):
        self.assertEqual(self.graph_json("coyote time", "--to", "ledge forgiveness")["path"], [])
        self.assertIn("Both names mean",
                      self.graph_text("coyote time", "--to", "ledge forgiveness"))

    def test_unclear_ends_offer_choices(self):
        output = self.graph_json("coyote time", "--to", "jump")
        self.assertEqual((output["to_status"], output["target"], output["path"]),
                         ("choices", None, None))
        self.assertGreater(len(output["to_suggestions"]), 0)
        self.assertIn("No single clear match for 'jump'",
                      self.graph_text("coyote time", "--to", "jump"))


class GraphFileTests(GraphCase):
    def problems(self):
        self.save()
        code, out, err = self.run_cli("check")
        self.assertEqual((code, out), (1, "") if err else (0, out))
        return err.splitlines()

    def test_valid_graph_is_counted(self):
        code, out, err = self.run_cli("check")
        self.assertEqual((code, err), (0, ""))
        self.assertIn("6 nodes, 8 links and 1 technique.", out)
        self.assertNotIn("Note:", out)

    def test_gaps_are_notes_not_errors(self):
        del self.graph["nodes"]["i-frames"]
        self.graph["techniques"]["spare"] = technique("Spare")
        self.save()
        code, out, err = self.run_cli("check")
        self.assertEqual((code, err), (0, ""))
        self.assertIn("without a graph entry: i-frames", out)
        self.assertIn("no term uses: spare", out)

    def test_each_problem_is_reported_once_with_its_location(self):
        coyote = "nodes: coyote-time"
        grace = "techniques: grace-timer"
        cases = [
            (("reviewed",), None, "'reviewed' must be a non-empty string"),
            (("reviewed",), "2026-02-30", "'reviewed' must be a real date"),
            (("nodes",), [], "'nodes' must be a JSON object"),
            (("techniques",), [], "'techniques' must be a JSON object"),
            (("nodes", "missing-term"), node(), "nodes: missing-term: term does not exist"),
            (("nodes", "hitstop"), [], "nodes: hitstop: must be a JSON object"),
            (("nodes", "coyote-time", "intent"), " ", f"{coyote}: 'intent' must be"),
            (("nodes", "coyote-time", "tests"), [], f"{coyote}: 'tests' needs at least one"),
            (("nodes", "coyote-time", "tests"), [3], f"{coyote}: 'tests' must be an array"),
            (("nodes", "coyote-time", "techniques"), ["nope"],
             f"{coyote}: technique 'nope' does not exist"),
            (("nodes", "coyote-time", "techniques"), [{}], f"{coyote}: 'techniques' must be"),
            (("nodes", "coyote-time", "links"), {}, f"{coyote}: 'links' must be an array"),
            (("nodes", "coyote-time", "links"), ["x"], f"{coyote}: link 1: must be a JSON"),
            (("nodes", "coyote-time", "links"), [link("needs", "hitstop")],
             f"{coyote}: link 1: 'type' must be one of"),
            (("nodes", "coyote-time", "links"), [link("requires", "nope")],
             f"{coyote}: link 1: target term 'nope' does not exist"),
            (("nodes", "coyote-time", "links"), [link("requires", "coyote-time")],
             f"{coyote}: link 1: points to its own term"),
            (("nodes", "coyote-time", "links"), [link("requires", ["hitstop"])],
             f"{coyote}: link 1: 'target' must be a non-empty string"),
            (("nodes", "coyote-time", "links"), [{"type": "requires", "target": "hitstop"}],
             f"{coyote}: link 1: missing 'why'"),
            (("nodes", "coyote-time", "links"),
             [link("requires", "hitstop"), link("requires", "hitstop", "Again.")],
             f"{coyote}: link 2: repeats the 'requires' link to 'hitstop'"),
            (("techniques", "Bad Id"), technique("Bad"), "techniques: Bad Id: technique id must be kebab"),
            (("techniques", "grace-timer", "title"), 4, f"{grace}: 'title' must be"),
            (("techniques", "grace-timer", "engines"), [], f"{grace}: 'engines' must be"),
            (("techniques", "grace-timer", "engines", "unity"), "x", f"{grace}: unity: must be"),
            (("techniques", "grace-timer", "engines", "gamemaker"), {},
             f"{grace}: unknown engine 'gamemaker'"),
            (("techniques", "grace-timer", "engines", "unreal", "url"), "http://example.com",
             f"{grace}: unreal: 'url' must be a valid https"),
            (("techniques", "grace-timer", "engines", "godot", "advice"), "",
             f"{grace}: godot: 'advice' must be"),
        ]
        original = json.dumps(self.graph)
        for path, value, expected in cases:
            with self.subTest(expected):
                self.graph = json.loads(original)
                parent = self.graph
                for key in path[:-1]:
                    parent = parent[key]
                parent[path[-1]] = value
                problems = self.problems()
                self.assertEqual(len(problems), 1, problems)
                self.assertIn(f"error: graph.json: {expected}", problems[0])

    def test_missing_fields(self):
        original = json.dumps(self.graph)
        for path in (("reviewed",), ("nodes",), ("techniques",),
                     *(("nodes", "coyote-time", field) for field in node()),
                     ("techniques", "grace-timer", "title"),
                     ("techniques", "grace-timer", "engines"),
                     ("techniques", "grace-timer", "engines", "godot"),
                     ("techniques", "grace-timer", "engines", "godot", "url")):
            with self.subTest(path):
                self.graph = json.loads(original)
                parent = self.graph
                for key in path[:-1]:
                    parent = parent[key]
                del parent[path[-1]]
                problems = self.problems()
                self.assertEqual(len(problems), 1, problems)
                self.assertIn("missing", problems[0])
                self.assertIn(f"'{path[-1]}'", problems[0])

    def test_same_target_with_different_types_is_allowed(self):
        self.graph["nodes"]["hitstop"] = node(link("exception", "i-frames"),
                                              link("interacts", "i-frames"))
        self.assertEqual(self.problems(), [])

    def test_requires_cycle_is_rejected(self):
        self.graph["nodes"]["state-machine"]["links"].append(link("requires", "bullet-time"))
        (problem,) = self.problems()
        self.assertIn("'requires' links form a cycle", problem)
        chain = problem.split("cycle: ")[1].split(" -> ")
        self.assertEqual((len(chain), chain[0]), (4, chain[-1]))
        steps = {"coyote-time": "state-machine", "state-machine": "bullet-time",
                 "bullet-time": "coyote-time"}
        for source, target in zip(chain, chain[1:]):
            self.assertEqual(steps[source], target)

    def test_shared_prerequisites_and_other_cycles_are_allowed(self):
        self.graph["nodes"]["bullet-time"]["links"].append(link("requires", "state-machine"))
        self.graph["nodes"]["state-machine"]["links"].append(link("exception", "bullet-time"))
        self.assertEqual(self.problems(), [])

    def test_prerequisite_cannot_also_be_an_alternative(self):
        for kinds in (("requires", "alternative"), ("alternative", "requires")):
            with self.subTest(kinds):
                self.graph["nodes"]["hitstop"] = node(*(link(kind, "i-frames") for kind in kinds))
                (problem,) = self.problems()
                self.assertIn("nodes: hitstop: 'i-frames' cannot be both", problem)

    def test_unreadable_graph_stops_only_commands_that_use_it(self):
        self.write("graph.json", "{")
        for args in (["graph", "coyote time"], ["check"], ["stale"]):
            with self.subTest(args):
                code, out, err = self.run_cli(*args)
                self.assertEqual((code, out), (1, ""))
                self.assertIn("graph.json: invalid JSON", err)
        for args in (["search", "coyote time"], ["plan", "coyote time"]):
            with self.subTest(args):
                self.assertEqual(self.run_cli(*args)[0], 0)

    def test_copy_without_a_graph(self):
        (self.data / "graph.json").unlink()
        code, out, err = self.run_cli("graph", "coyote time", "--json")
        self.assertEqual((code, out), (1, ""))
        self.assertIn("graph.json: file not found", err)
        self.assertIn("search and plan commands still work", err)
        for command in ("check", "stale"):
            self.assertEqual(self.run_cli(command)[0], 0)
        self.assertIn("graph command is unavailable", self.run_cli("check")[1])

    def test_stale_includes_the_graph(self):
        self.assertNotIn("graph.json", self.run_cli("stale")[1])
        self.graph["reviewed"] = days_ago(200)
        self.save()
        self.assertIn("graph  graph.json", self.run_cli("stale")[1])

    def test_bad_usage_exits_2(self):
        for args in (["graph"], ["graph", "?!"], ["graph", "jump", "--depth", "4"],
                     ["graph", "jump", "--depth", "0"], ["graph", "jump", "--engine", "gamemaker"],
                     ["graph", "jump", "--to", " "]):
            with self.subTest(args):
                self.assertEqual(self.run_cli(*args)[0], 2)


if __name__ == "__main__":
    unittest.main()
