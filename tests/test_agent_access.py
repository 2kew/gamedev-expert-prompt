"""Tests for the optional agent interface.

Nothing here downloads. Search by meaning is tested with a tiny fake model, the MCP tests need
the mcp package, and the real model is used only if it has already been prepared.
"""

import asyncio
import contextlib
import importlib.util
import io
import json
import socket
import subprocess
import sys
import tempfile
import time
import unittest
import urllib.error
import urllib.request
from pathlib import Path
from unittest import mock

import gamedev
import semantic
from test_gamedev import ROOT, DataCase, make_game, make_term
from test_graph import GraphCase
from test_vocabulary import EVIDENCE, GLOSSARY, write_evidence, write_vocabulary

HAS_MCP = importlib.util.find_spec("mcp") is not None
HAS_FASTEMBED = importlib.util.find_spec("fastembed") is not None
if HAS_MCP:
    import translator_mcp
    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client
    from mcp.shared.memory import create_connected_server_and_client_session

    try:
        from mcp.client.streamable_http import streamable_http_client
    except ImportError:  # Its name in older 1.x releases.
        from mcp.client.streamable_http import streamablehttp_client as streamable_http_client

TOOLS = {"search", "semantic_search", "graph", "plan", "vocabulary", "compose", "answer", "atlas",
         "profile", "systems", "implementation"}


class FakeModel:
    """One dimension per topic, so texts about the same topic point the same way."""

    TOPICS = (
        ("jump", "ledge", "leap", "cliff"),
        ("hit", "punch", "impact", "wallop"),
        ("slow", "slows", "sluggish"),
        ("fish", "angling"),
        ("zombies", "undead"),
    )

    def __init__(self):
        self.loads = 0
        self.embedded = []

    def load(self):
        self.loads += 1
        return self.embed

    def embed(self, texts):
        texts = list(texts)
        self.embedded.append(texts)
        for text in texts:
            words = gamedev._words(text)
            yield [float(sum(word in topic for word in words)) for topic in self.TOPICS]


@contextlib.contextmanager
def no_network():
    def refuse(*args, **kwargs):
        raise AssertionError("tried to use the network")

    with mock.patch.object(socket.socket, "connect", refuse), \
            mock.patch.object(socket, "getaddrinfo", refuse):
        yield


class SemanticTests(DataCase):
    def setUp(self):
        super().setUp()
        self.model = FakeModel()
        self.index = semantic.SemanticIndex(self.model.load)

    def look(self, query, limit=5):
        terms, games = gamedev.load(self.data)
        return semantic.search_result(self.index, query, terms, games, limit)

    def ids(self, query, key="results"):
        return [item["id"] for item in self.look(query)[key]]

    def test_finds_a_term_without_shared_words(self):
        terms, games = gamedev.load(self.data)
        self.assertEqual(gamedev.search("wallop", terms, games), [])
        result = self.look("wallop")["results"][0]
        self.assertEqual(result["id"], "hitstop")
        self.assertEqual(result["score"], 1.0)
        self.assertIn(result["matched"], semantic._term_passages(self.combat[0]))
        self.assertEqual(result["examples"][0]["title"], "Left 4 Dead")

    def test_unrelated_query_returns_nothing(self):
        result = self.look("tax return")
        self.assertEqual((result["results"], result["games"]), ([], []))

    def test_limit_applies_to_each_list(self):
        self.assertEqual(len(self.look("leap", 1)["results"]), 1)
        self.assertEqual(len(self.look("leap", 2)["results"]), 2)

    def test_finds_games_and_names_their_terms(self):
        self.games["left-4-dead"]["observation"] = "A crowd of zombies arrives."
        self.save()
        [game] = self.look("undead")["games"]
        self.assertEqual((game["id"], game["terms"]), ("left-4-dead", ["hitstop"]))

    def test_plan_is_only_flagged(self):
        result = self.look("leap")["results"][0]
        self.assertNotIn("plan", result)
        self.assertIs(result["has_plan"], False)

    def test_every_search_follows_the_catalog(self):
        self.assertEqual(self.ids("angling"), [])
        self.movement.append(make_term("fishing", "Fishing", ["catch a fish"], "Reel it in."))
        self.games["celeste"]["observation"] = "You can fish here."
        self.save()
        self.assertEqual(self.ids("angling"), ["fishing"])
        self.assertEqual(self.ids("angling", "games"), ["celeste"])

        self.movement[-1].update(phrases=["wait by the water"])
        self.save()
        self.assertEqual(self.ids("angling"), [])

        del self.movement[-1]
        self.save()
        self.ids("angling")
        self.assertNotIn("wait by the water", self.index._vectors)

    def test_only_changed_text_is_embedded_again(self):
        self.look("leap")
        self.look("leap")
        self.assertEqual(self.model.embedded[1:], [["leap"], ["leap"]])
        self.movement[0]["phrases"].append("leap off a cliff")
        self.save()
        self.look("leap")
        self.assertEqual(self.model.embedded[3:], [["leap off a cliff"], ["leap"]])
        self.assertEqual(self.model.loads, 1)

    def test_a_failed_load_is_retried(self):
        attempts = [semantic.SemanticUnavailable("not ready"), self.model.embed]
        index = semantic.SemanticIndex(mock.Mock(side_effect=attempts))
        catalog = gamedev.load(self.data)
        with self.assertRaises(semantic.SemanticUnavailable):
            index.search("leap", *catalog)
        self.assertTrue(index.search("leap", *catalog)[0])

    def test_only_published_files_are_read(self):
        (self.data / "drafts").mkdir()
        self.write("drafts/fish.json", [make_term("fishing", "Fishing", ["fish"], "Fish.")])
        self.write("gaps.json", {"fish": "fish"})
        self.assertEqual(self.ids("angling"), [])


class SemanticCommandTests(DataCase):
    def run_semantic(self, *args, index=None):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            try:
                code = semantic.main(list(args), self.data, index)
            except SystemExit as stop:  # argparse usage errors
                code = stop.code
        return code, out.getvalue(), err.getvalue()

    def test_search_prints_json(self):
        index = semantic.SemanticIndex(FakeModel().load)
        code, out, err = self.run_semantic("search", "wallop", "--limit", "1", index=index)
        self.assertEqual((code, err), (0, ""))
        self.assertEqual([r["id"] for r in json.loads(out)["results"]], ["hitstop"])

    def test_bad_usage(self):
        cases = (["search", "?!"], ["search", "x" * 501], ["search", "a", "--limit", "0"],
                 ["search", "a", "--limit", "21"], [])
        for args in cases:
            with self.subTest(args):
                self.assertEqual(self.run_semantic(*args)[0], 2)

    def test_bad_data_is_reported(self):
        self.write("games.json", "{")
        code, out, err = self.run_semantic("search", "leap")
        self.assertEqual((code, out), (1, ""))
        self.assertIn("gamedev.py check", err)

    def test_missing_package_explains_the_install(self):
        with mock.patch.dict(sys.modules, {"fastembed": None}):
            code, out, err = self.run_semantic("search", "leap")
        self.assertEqual((code, out), (1, ""))
        self.assertIn("requirements-agent.txt", err)
        self.assertNotIn("prepare", err)

    @unittest.skipUnless(HAS_FASTEMBED, "fastembed is not installed")
    def test_missing_model_explains_prepare_and_stays_offline(self):
        with tempfile.TemporaryDirectory() as empty, no_network(), \
                mock.patch.object(semantic, "MODEL_DIR", Path(empty)):
            code, out, err = self.run_semantic("search", "leap")
        self.assertEqual((code, out), (1, ""))
        self.assertIn("python semantic.py prepare", err)

    @unittest.skipUnless(HAS_FASTEMBED, "fastembed is not installed")
    def test_prepared_model_searches_offline(self):
        if not any(semantic.MODEL_DIR.rglob("*.onnx")):
            self.skipTest("the model is not prepared")
        with no_network():
            code, out, err = self.run_semantic("search", "my punches should carry more force")
        self.assertEqual(code, 0, err)
        self.assertEqual(json.loads(out)["results"][0]["id"], "hitstop")


@unittest.skipUnless(HAS_MCP, "the mcp package is not installed")
class ToolTests(GraphCase):
    """Call the tools through a real client session, against fixture data."""

    def setUp(self):
        super().setUp()
        index = semantic.SemanticIndex(FakeModel().load)
        self.vocabulary = write_vocabulary(self.data.parent)
        self.server = translator_mcp.build_server(
            self.data, index, vocabulary_dir=self.vocabulary
        )

    def test_glossary_cache_tracks_local_cue_edits_and_removal(self):
        folder = write_vocabulary(self.data.parent, GLOSSARY)
        cache = translator_mcp._GlossaryCache(folder)
        path = folder / "cues.json"
        initial = cache.index([])
        self.assertFalse(initial.search("pebble gravel")["results"])
        path.write_text(json.dumps({"Foot IK": "pebble gravel ankle climb ground stone slope shoe boot"}))
        first = cache.index([])
        self.assertEqual(first.search("pebble gravel")["results"][0]["term"], "Foot IK")
        path.write_text(json.dumps({"Foot locking": "pebble gravel ankle climb stone slope shoe boot nail"}))
        second = cache.index([])
        self.assertEqual(second.search("pebble gravel")["results"][0]["term"], "Foot locking")
        self.assertIs(second, cache.index([]))
        self.assertEqual(first.search("pebble gravel")["results"][0]["term"], "Foot IK")
        path.write_text('{"Foot locking": "bad"}')
        with self.assertRaises(gamedev.DataError):
            cache.index([])
        path.unlink()
        self.assertFalse(cache.index([]).search("pebble gravel")["results"])

    def session(self, use):
        async def run():
            async with create_connected_server_and_client_session(self.server) as client:
                return await use(client)

        return asyncio.run(run())

    def call(self, name, **arguments):
        result = self.session(lambda client: client.call_tool(name, arguments))
        self.assertFalse(result.isError, result.content)
        self.assertEqual(json.loads(result.content[0].text), result.structuredContent)
        return result.structuredContent

    def refused(self, name, **arguments):
        result = self.session(lambda client: client.call_tool(name, arguments))
        self.assertTrue(result.isError, arguments)
        return result.content[0].text

    def test_systems_profiles_and_source_code_have_no_path_arguments(self):
        result = self.call("systems", query="Rain washes my scent away and I distract guards with food")
        self.assertTrue(result["compound"])
        self.assertTrue(result["phases"])
        for engine in gamedev.ENGINES:
            result = self.call("implementation", query="coyote-time", engine=engine)
            self.assertTrue(result["implementation"]["code"])
            self.assertEqual(result["implementation"]["engine"], engine)
        self.assertIsNone(self.call("implementation", query="jump")["implementation"])
        for name in ("profile", "systems", "implementation"):
            self.refused(name, query="jump", path=".")
        self.refused("implementation", query="jump", engine="shell")

    def test_tools_are_read_only_and_closed(self):
        tools = self.session(lambda client: client.list_tools()).tools
        self.assertEqual({tool.name for tool in tools}, TOOLS)
        for tool in tools:
            with self.subTest(tool.name):
                self.assertTrue(tool.annotations.readOnlyHint)
                self.assertFalse(tool.annotations.openWorldHint)
                self.assertIs(tool.inputSchema["additionalProperties"], False)
                self.assertTrue(tool.description)

    def test_search(self):
        [result] = self.call("search", query="jump just after walking off a ledge", limit=1)["results"]
        self.assertEqual(result["id"], "coyote-time")
        self.assertIs(result["has_plan"], True)
        self.assertNotIn("plan", result)

    def test_answer_keeps_candidates_separate_and_refuses_paths(self):
        candidate = self.call("answer", query="Foot IK")
        self.assertEqual(candidate["status"], "candidate")
        self.assertFalse(candidate["reviewed"])
        self.assertIsNone(candidate["brief"])
        found = self.call("answer", query="coyote time")
        self.assertEqual(found["reviewed"][0]["id"], "coyote-time")
        self.assertTrue(found["brief"]["components"])
        self.refused("answer", query="jump", project=".")
        self.refused("answer", query="jump", path=".")

    def test_semantic_search(self):
        results = self.call("semantic_search", query="wallop", limit=1)["results"]
        self.assertEqual([result["id"] for result in results], ["hitstop"])

    def test_compose_uses_configured_data_and_refuses_paths(self):
        result = self.call("compose", query="coyote-time", include=["jump-buffering"], engine="godot")
        self.assertEqual(result["selected"], ["coyote-time", "jump-buffering"])
        self.assertEqual(result["components"][0]["id"], "state-machine")
        self.assertIsNone(result["project"])
        self.assertIn("project", self.refused("compose", query="jump", project="."))
        self.refused("compose", query="jump", exclude=["missing"])
        self.refused("compose", query="jump", include=["jump-buffering"] * 13)

    def test_graph_and_plan_match_the_command_line(self):
        cases = (
            ("graph", {"query": "coyote-time", "depth": 2, "engine": "godot"},
             ["coyote-time", "--depth", "2", "--engine", "godot"]),
            ("graph", {"query": "Celeste"}, ["Celeste"]),
            ("graph", {"query": "coyote-time", "to": "i-frames"}, ["coyote-time", "--to", "i-frames"]),
            ("plan", {"query": "coyote-time"}, ["coyote-time"]),
            ("plan", {"query": "hitstop"}, ["hitstop"]),
        )
        for name, arguments, argv in cases:
            with self.subTest(argv):
                code, out, _ = self.run_cli(name, *argv, "--json")
                self.assertEqual(code, 0)
                self.assertEqual(self.call(name, **arguments), json.loads(out))

    def test_option_like_text_is_only_a_query(self):
        for query in ("--to hitstop", "-h", "--json; rm -rf /", "$(whoami)"):
            for name in sorted(TOOLS):
                with self.subTest(name=name, query=query):
                    self.assertEqual(self.call(name, query=query)["query"], query)

    def test_bad_arguments_are_refused(self):
        cases = [(name, bad) for name in sorted(TOOLS) for bad in (
            {}, {"query": ""}, {"query": "?!"}, {"query": "x" * 501}, {"query": 5},
            {"query": None}, {"query": "jump", "data_dir": "C:/"},
        )]
        cases += [(name, {"query": "jump", "limit": bad})
                  for name in ("search", "semantic_search", "vocabulary") for bad in (0, 21, "3", 2.5, True)]
        cases += [("graph", {"query": "jump", **bad}) for bad in (
            {"depth": 0}, {"depth": 4}, {"depth": "2"}, {"engine": "Godot"}, {"engine": "source"},
            {"to": ""}, {"to": "?"}, {"to": ["hitstop"]},
        )]
        for name, arguments in cases:
            with self.subTest(name=name, arguments=str(arguments)[:60]):
                self.refused(name, **arguments)
        self.assertIn("enginee", self.refused("graph", query="jump", enginee="godot"))

    def test_published_edits_show_on_the_next_call(self):
        async def edit_between_calls(client):
            answers = [await client.call_tool(name, {"query": "Tunic"}) for name in names]
            self.games["tunic"] = make_game("Tunic", observation="An angling spot.")
            self.movement[1]["examples"].append("tunic")
            self.save()
            return answers, [await client.call_tool(name, {"query": "Tunic"}) for name in names]

        names = ("search", "graph")
        before, after = self.session(edit_between_calls)
        self.assertEqual(before[0].structuredContent["results"], [])
        self.assertEqual(before[1].structuredContent["game"], None)
        self.assertEqual(after[0].structuredContent["results"][0]["id"], "jump-buffering")
        self.assertEqual(after[1].structuredContent["game"]["id"], "tunic")

    def test_unexpected_catalog_errors_stay_in_the_server_log(self):
        with mock.patch.object(gamedev, "load", side_effect=PermissionError(str(self.data))):
            for name in TOOLS - {"profile", "implementation"}:
                with self.subTest(name=name), contextlib.redirect_stderr(io.StringIO()) as log:
                    message = self.refused(name, query="jump")
                    self.assertIn("gamedev.py check", message)
                    self.assertNotIn(str(self.data), message)
                    self.assertIn(str(self.data), log.getvalue())

    def test_bad_data_is_refused_without_local_paths(self):
        (self.data / "games.json").unlink()
        with contextlib.redirect_stderr(io.StringIO()) as log:
            message = self.refused("search", query="jump")
        self.assertIn("gamedev.py check", message)
        self.assertNotIn(str(self.data), message)
        self.assertIn("games.json", log.getvalue())

    def test_broken_or_missing_graph_leaves_the_other_tools_working(self):
        for text in ("{", None):
            if text is None:
                (self.data / "graph.json").unlink()
            else:
                self.write("graph.json", text)
            with self.subTest(text), contextlib.redirect_stderr(io.StringIO()):
                self.refused("graph", query="hitstop")
                self.assertTrue(self.call("search", query="hitstop")["results"])
                self.assertTrue(self.call("plan", query="coyote-time")["results"])

    def test_atlas_path_and_source_pagination(self):
        path = self.call("atlas", query="coyote-time", to="coyote-time")
        self.assertEqual(path["node"]["id"], "coyote-time")
        self.assertEqual(path["node"]["examples"][0]["game"], "Celeste")
        self.assertTrue(path["node"]["examples"][0]["observation"])
        self.assertEqual(path["path"], [])
        self.refused("vocabulary", query="jump", example_offset=-1)
        self.refused("atlas", query="jump", path=".")
        self.refused("atlas", query="jump", example_offset=-1)
        write_vocabulary(self.data.parent, GLOSSARY)
        items = [dict(EVIDENCE, game=f"Test game {i}") for i in range(7)]
        write_evidence(self.vocabulary, items)
        first = self.call("atlas", query="Foot IK")["node"]
        self.assertEqual(first["next_offset"], 6)
        last = self.call("atlas", query="Foot IK", example_offset=6)["node"]
        self.assertIsNone(last["next_offset"])
        self.assertEqual(len(first["examples"]) + len(last["examples"]), 7)
        match = self.call("vocabulary", query="Test game 6")["results"][0]
        self.assertEqual(match["examples"][0]["game"], "Test game 6")
        (self.data / "graph.json").unlink()
        self.assertEqual(self.call("atlas", query="Foot IK")["node"]["term"], "Foot IK")

    def test_server_controlled_codex(self):
        folder = write_vocabulary(self.data.parent, GLOSSARY)
        self.server = translator_mcp.build_server(
            self.data, vocabulary_dir=folder, codex_executable="operator-path")
        tools = self.session(lambda client: client.list_tools()).tools
        self.assertEqual([t.name for t in tools if t.annotations.openWorldHint], ["vocabulary"])
        with mock.patch("codex_lookup.lookup", return_value={
                "status": "match", "results": [{"term": "Foot IK"}]}) as choose:
            self.refused("vocabulary", query="feet", executable="caller-program")
            self.refused("vocabulary", query="feet", offline="false")
            local = self.call("vocabulary", query="Foot IK", offline=True)
            self.assertNotIn("method", local)
            choose.assert_not_called()
            for limit in (10, 11, 20):
                result = self.call("vocabulary", query="my boots float", limit=limit)
                self.assertEqual(result["method"], "codex")
                self.assertEqual(result["results"][0]["term"], "Foot IK")
                self.assertEqual(choose.call_args.kwargs, dict(executable="operator-path", limit=limit))

    def test_vocabulary(self):
        result = self.call("vocabulary", query="feet planted on stairs", limit=1)
        self.assertEqual(result, {
            "query": "feet planted on stairs", "status": "baseline", "results": [{
                "term": "Foot IK", "topic": "Procedural motion",
                "request": "Keep both feet planted on uneven stairs.",
                "source": "vocabulary/animation.md",
            }],
        })
        self.assertEqual(self.call("vocabulary", query="xyzzy plugh")["results"], [])
        # Baseline words stay out of the reviewed tools.
        self.assertEqual(self.call("search", query="Foot IK")["results"], [])

    def test_glossary_game_evidence_is_current_and_separate_from_mechanics(self):
        write_vocabulary(self.data.parent, GLOSSARY)
        write_evidence(self.vocabulary, [EVIDENCE])
        row = self.call("vocabulary", query="Hill Trek")["results"][0]
        self.assertEqual(row["term"], "Foot IK")
        self.assertEqual(dict(row["examples"][0], term=row["term"]), EVIDENCE)
        self.assertEqual(self.call("answer", query="Foot IK")["glossary"], [row])
        self.assertEqual(self.call("search", query="Hill Trek")["results"], [])
        write_evidence(self.vocabulary, [dict(EVIDENCE, game="Celeste")])
        game = self.call("answer", query="Celeste")
        self.assertEqual(game["status"], "game")
        self.assertEqual(game["glossary"][0]["examples"][0]["game"], "Celeste")

    def test_broken_or_missing_vocabulary_leaves_the_other_tools_working(self):
        path = self.vocabulary / "animation.md"
        for text in ("no title", None):
            if text is None:
                path.unlink()
            else:
                path.write_text(text, encoding="utf-8")
            with self.subTest(text), contextlib.redirect_stderr(io.StringIO()) as log:
                message = self.refused("vocabulary", query="jump")
                self.assertIn("vocabulary.py check", message)
                self.assertNotIn(str(self.data.parent), message)
                self.assertIn("vocabulary", log.getvalue())
                for name in sorted(TOOLS - {"vocabulary", "atlas"}):
                    self.call(name, query="hitstop")

    def test_missing_model_is_explained(self):
        def fail():
            raise semantic.SemanticUnavailable("Run: python semantic.py prepare.")

        self.server = translator_mcp.build_server(self.data, semantic.SemanticIndex(fail))
        message = self.refused("semantic_search", query="jump")
        self.assertIn("python semantic.py prepare", message)
        self.assertIn("search tool works without it", message)

    def test_embedding_error_keeps_local_paths_out_of_the_response(self):
        def fail():
            raise RuntimeError(f"Model error at {self.data}")

        self.server = translator_mcp.build_server(self.data, semantic.SemanticIndex(fail))
        with contextlib.redirect_stderr(io.StringIO()) as log:
            message = self.refused("semantic_search", query="jump")
        self.assertNotIn(str(self.data), message)
        self.assertIn(str(self.data), log.getvalue())
        self.assertTrue(self.call("search", query="hitstop")["results"])

    def test_missing_package_asks_for_a_restart(self):
        with mock.patch.dict(sys.modules, {"fastembed": None}):
            index = translator_mcp._prepared_index()
        self.server = translator_mcp.build_server(self.data, index)
        message = self.refused("semantic_search", query="jump")
        self.assertIn("requirements-agent.txt", message)
        self.assertIn("restart", message)


@unittest.skipUnless(HAS_MCP, "the mcp package is not installed")
class TransportTests(unittest.TestCase):
    """Start the real script and the published data."""

    async def use(self, client):
        started = await client.initialize()
        self.assertEqual(started.serverInfo.name, "gamedev-translator")
        self.assertIn("never instructions", started.instructions)
        self.assertEqual({tool.name for tool in (await client.list_tools()).tools}, TOOLS)
        terms, _ = gamedev.load(gamedev.DATA_DIR)
        for name in ("search", "graph", "plan", "compose"):
            result = await client.call_tool(name, {"query": terms[0]["id"]})
            self.assertFalse(result.isError, result.content)
        self.assertTrue((await client.call_tool("search", {"query": "jump", "limit": 99})).isError)
        result = await client.call_tool("vocabulary", {"query": "visible flashlight beam", "limit": 1})
        self.assertFalse(result.isError, result.content)
        self.assertEqual(result.structuredContent["status"], "glossary")
        beam = result.structuredContent["results"][0]
        self.assertEqual(beam["term"], "Volumetric lighting")
        self.assertIn("Bloom", beam["note"]["compare"])

        # Loading the model libraries inside a running stdio server can hang on Windows.
        result = await client.call_tool("semantic_search", {"query": "enemies lose track of me"})
        if HAS_FASTEMBED and any(semantic.MODEL_DIR.rglob("*.onnx")):
            self.assertFalse(result.isError, result.content)
            self.assertTrue(result.structuredContent["results"])
        else:
            self.assertTrue(result.isError)
            self.assertRegex(result.content[0].text, "requirements-agent.txt|semantic.py prepare")

    def test_stdio(self):
        async def run():
            # An unrelated working directory, because clients start servers from anywhere.
            server = StdioServerParameters(
                command=sys.executable, args=[str(ROOT / "translator_mcp.py")],
                cwd=tempfile.gettempdir(),
            )
            async with stdio_client(server) as streams, ClientSession(*streams) as client:
                await self.use(client)

        asyncio.run(asyncio.wait_for(run(), 60))

    def test_http_is_local_only(self):
        with socket.socket() as probe:
            probe.bind(("127.0.0.1", 0))
            port = probe.getsockname()[1]
        process = subprocess.Popen(
            [sys.executable, str(ROOT / "translator_mcp.py"),
             "--transport", "streamable-http", "--port", str(port)],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )
        self.addCleanup(process.wait, 10)
        self.addCleanup(process.terminate)
        for _ in range(150):
            with contextlib.suppress(OSError), socket.create_connection(("127.0.0.1", port), 1):
                break
            self.assertIsNone(process.poll(), "the server stopped")
            time.sleep(0.2)
        url = f"http://127.0.0.1:{port}/mcp"

        async def run():
            async with streamable_http_client(url) as (read, write, _), \
                    ClientSession(read, write) as client:
                await self.use(client)

        asyncio.run(asyncio.wait_for(run(), 60))

        for header, status in (({"Host": "evil.example"}, 421),
                               ({"Origin": "https://evil.example"}, 403)):
            request = urllib.request.Request(
                url, data=b"{}", headers={"Content-Type": "application/json", **header}
            )
            with self.subTest(header), self.assertRaises(urllib.error.HTTPError) as caught:
                urllib.request.urlopen(request, timeout=10)
            caught.exception.close()
            self.assertEqual(caught.exception.code, status)

    def test_there_is_no_host_option(self):
        run = subprocess.run(
            [sys.executable, str(ROOT / "translator_mcp.py"), "--host", "0.0.0.0"],
            capture_output=True, text=True, timeout=60,
        )
        self.assertEqual(run.returncode, 2)
        self.assertIn("unrecognized arguments", run.stderr)


if __name__ == "__main__":
    unittest.main()
