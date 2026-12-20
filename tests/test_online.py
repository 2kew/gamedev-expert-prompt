"""Exercise the same agent tools over JSON and MCP. No model or remote connection required."""
import asyncio
import base64
from contextlib import suppress
import importlib.util
import json
import os
from pathlib import Path
import secrets
import socket
import subprocess
import sys
import time
import unittest
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import Request, urlopen

import evaluate_online
import online
import vocabulary

ROOT = Path(__file__).resolve().parents[1]


class SelectionTests(unittest.TestCase):
    def test_threshold_abstentions_and_digest(self):
        self.assertEqual(len(evaluate_online.questions()), 240)
        cases = [dict(term="target")] * 240
        for right in (216, 217):
            report = evaluate_online.grade(cases, ["target"] * right + [None] * (240 - right))
            self.assertEqual(report["passed"], right > 216)
            self.assertEqual(report["abstained"], 240 - right)
        with self.assertRaises(ValueError):
            evaluate_online.grade(cases, ["target"])
        with self.assertRaises(ValueError):
            evaluate_online.questions(Path(__file__))

    def test_prediction_reuse_and_order(self):
        answers = [{"results": [{"term": "same"}]}, {"results": []}]
        with patch("codex_lookup.lookup_batch", side_effect=[answers, answers[:1]]) as backend:
            self.assertEqual(evaluate_online.predict(["a", "b", "c"], [], "exe", 2), ["same", None, "same"])
        self.assertEqual([c.args[0] for c in backend.call_args_list], [["a", "b"], ["c"]])

    def test_private_fields_and_local_examples(self):
        row = dict(term="Alpha", topic="A", definition="definition", check="check",
                   implementation="implementation", request="private",
                   examples=[{"game": str(i)} for i in range(8)])
        term = dict(id="b", term="Beta", definition="b", implementation="impl", tradeoff="risk",
                    phrases=["private"], plan={"tests": ["test"]})
        with patch("codex_lookup.lookup", return_value={
                "status": "clarify", "clarification": "Which?", "results": [{"term": "Alpha"}]}) as mock:
            out = vocabulary.codex_search("example", [row], [term], "exe", 1, 6)
            self.assertEqual(out["clarification"], "Which?")
            self.assertEqual(out["results"][0]["examples"], row["examples"][6:])
            self.assertEqual(mock.call_args.args[1][-1]["check"], "test")
            self.assertNotIn("private", str(mock.call_args.args[1]))

    def test_timeout_and_retry_diagnostics(self):
        from unittest.mock import AsyncMock, Mock
        import codex_lookup
        server = Mock()
        server.list_tools = AsyncMock(return_value=[type("Tool", (), {"name": "vocabulary"})()])
        server.call_tool = AsyncMock()
        app = online.gateway(server, 8989, "a" * 32)
        scope = dict(type="http", method="POST", path="/v1/tools/vocabulary", headers=[
            (b"host", b"localhost:8989"), (b"authorization", b"Bearer " + b"a" * 32),
            (b"content-type", b"application/json")])
        for exc, status in [(TimeoutError(), 408), (codex_lookup.Busy(), 429),
                            (codex_lookup.LookupError(), 503),
                            (ValueError("Codex lookup is already running."), 422)]:
            with self.subTest(status=status):
                send = AsyncMock()
                receive = AsyncMock(return_value=dict(type="http.request", body=b"{}"))
                if status == 408:
                    receive.side_effect = exc
                else:
                    wrapped = ValueError("execution failed")
                    wrapped.__cause__ = exc
                    server.call_tool.side_effect = wrapped
                asyncio.run(app(scope, receive, send))
                self.assertEqual(send.call_args_list[0].args[0]["status"], status)

    def test_weak_secrets_refused(self):
        for token in (None, "", "short", " " * 36):
            with self.assertRaises(ValueError):
                online.gateway(None, 8123, token)


@unittest.skipUnless(importlib.util.find_spec("mcp"), "MCP optional dependency")
class GatewayTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with socket.socket() as probe:
            probe.bind(("127.0.0.1", 0))
            port = probe.getsockname()[1]
        cls.base = f"http://127.0.0.1:{port}"
        cls.key = secrets.token_urlsafe(32)
        cls.headers = {"Authorization": "Bearer " + cls.key, "Content-Type": "application/json"}
        cls.server = subprocess.Popen(
            [sys.executable, "-B", str(ROOT / "translator_mcp.py"), "--transport", "online",
             "--port", str(port), "--offline"], env=dict(os.environ, GAMEDEV_MCP_TOKEN=cls.key),
            stdout=subprocess.DEVNULL)
        cls.addClassCleanup(cls.server.wait, 10)
        cls.addClassCleanup(cls.server.terminate)
        for _ in range(150):
            with suppress(OSError), socket.create_connection(("127.0.0.1", port), 1):
                return
            if cls.server.poll() is not None:
                raise RuntimeError("gateway exited")
            time.sleep(0.2)
        raise RuntimeError("gateway did not start")

    def call(self, path, data=None, **headers):
        req = Request(self.base + path, data, headers={**self.headers, **headers})
        with urlopen(req, timeout=60) as response:
            return json.load(response)

    def test_denied(self):
        for path in ("/mcp", "/v1/tools", "/v1/tools/answer"):
            for headers, status in ((dict(Authorization="Bearer invalid"), 401),
                                    (dict(Origin="https://untrusted.example"), 403),
                                    (dict(Host="other.example"), 421)):
                with self.assertRaises(HTTPError) as caught:
                    self.call(path, b"{}", **headers)
                with caught.exception as response:
                    self.assertEqual(response.code, status)
                    self.assertNotIn(self.key, response.read().decode())
        for path, data, status in (("bad", b"{}", 404), ("answer", b"[]", 400),
                                   ("answer", b" " * 65537, 413),
                                   ("vocabulary", b'{"query":"x","executable":"abc"}', 422),
                                   ("implementation", b'{"query":"x","out":"abc"}', 422)):
            with self.assertRaises(HTTPError) as caught:
                self.call("/v1/tools/" + path, data)
            with caught.exception as response:
                self.assertEqual(response.code, status)

    def test_json_agent(self):
        listing = self.call("/v1/tools")
        names = {tool["name"] for tool in listing["tools"]}
        self.assertTrue({"vocabulary", "implementation", "answer"} <= names)
        self.assertNotIn(self.key, str(listing))
        self.assertNotIn("semantic_search", names)
        self.assertIn("original demonstration", listing["instructions"])
        self.assertIn("no-web", listing["instructions"])
        description = next(t["description"] for t in listing["tools"] if t["name"] == "answer")
        self.assertIn("without guidance or images", description)
        out = self.call("/v1/tools/answer",
                        b'{"query":"Add jump buffering without coyote time.","bundle":true,"engine":"godot"}')
        self.assertEqual(out["bundle"]["rule_ids"], ["jump-buffering"])
        self.assertIn("check.gd", out["bundle"]["files"])
        fog = self.call("/v1/tools/answer", b'{"query":"I want fog in my game"}')
        self.assertEqual(fog["lesson"]["id"], "fog")
        self.assertEqual(fog["lesson"]["path"], "labs/fog.html")
        self.assertNotIn("127.0.0.1", json.dumps(fog["lesson"]))
        out = self.call("/v1/tools/answer",
                        b'{"query":"Should I use coyote time or jump buffering?","bundle":true,"engine":"unity"}')
        self.assertIsNone(out["bundle"])

    def test_mcp_agent(self):
        from mcp import ClientSession
        from contextlib import asynccontextmanager
        import httpx
        try:
            from mcp.client.streamable_http import streamable_http_client

            @asynccontextmanager
            async def connection():
                async with httpx.AsyncClient(headers=self.headers, trust_env=False) as client:
                    async with streamable_http_client(self.base + "/mcp", http_client=client) as streams:
                        yield streams
        except ImportError:
            from mcp.client.streamable_http import streamablehttp_client

            def connection():
                return streamablehttp_client(self.base + "/mcp", headers=self.headers)

        async def run():
            async with connection() as (r, w, _):
                async with ClientSession(r, w) as session:
                    await session.initialize()
                    out = await session.call_tool("implementation", {
                        "query": "coyote-time", "engine": "threejs", "bundle": True})
                    self.assertFalse(out.isError, out.content)
                    self.assertIn("check.mjs", out.structuredContent["bundle"]["files"])
                    guided = await session.call_tool("answer", {
                        "query": "better reflections and lighting", "guide": True, "discover": True})
                    self.assertFalse(guided.isError, guided.content[0])
                    self.assertTrue(guided.structuredContent["discovery"]["decisions"])
                    self.assertNotIn("local_profile", guided.structuredContent)
                    self.assertEqual(json.loads(guided.content[0].text), guided.structuredContent)
                    self.assertEqual([block.type for block in guided.content], ["text", "image", "image"])
                    for key, block in zip(("reflections", "bounce"), guided.content[1:]):
                        self.assertEqual(block.mimeType, "image/jpeg")
                        self.assertEqual(base64.b64decode(block.data),
                                         (ROOT / f"assets/comparisons/{key}.jpg").read_bytes())
                    turn = await session.call_tool("answer", {
                        "query": "better reflections and lighting", "pick": ["2", "3"], "images": False})
                    self.assertEqual(turn.structuredContent["guidance"]["selected"], ["shafts", "occlusion"])
                    self.assertEqual([block.type for block in turn.content], ["text"])
                    invalid = await session.call_tool("answer", {
                        "query": "better reflections and lighting", "pick": ["not an option"]})
                    self.assertTrue(invalid.isError)
                    self.assertIn("Repeat the original query", invalid.content[0].text)
        asyncio.run(asyncio.wait_for(run(), timeout=60))

    def test_agent_can_teach_without_an_image_or_a_preset(self):
        def explore(query):
            data = self.call("/v1/tools/answer", json.dumps(
                dict(query=query, guide=True, images=True)).encode())
            self.assertNotIn("inline_images", data)
            return data

        # A description can return a normal plan, even for an illustrated client.
        response = explore("I want guards to remember where they last saw me")
        guard = next(c for c in response["brief"]["components"] if c["id"] == "last-known-position")
        self.assertTrue(guard["selected"])
        self.assertTrue(guard["tests"])
        self.assertTrue(guard["rule"])
        # A technical name can instead provide a single, text-only choice.
        choice = explore("Life steal")["guidance"]["choices"][0]
        self.assertEqual(choice["term"], "Life steal")
        self.assertTrue(choice["test"])
        self.assertTrue(choice["example"]["url"])
        self.assertNotIn("illustration", choice)

    def test_json_comparisons(self):
        def send(**options):
            return self.call("/v1/tools/answer", json.dumps(
                dict(query="better reflections and lighting", **options)).encode())
        first = send(guide=True, discover=True)
        self.assertTrue(first["discovery"]["decisions"])
        self.assertNotIn("local_profile", first)
        self.assertNotIn("inline_images", first)
        self.assertEqual(first["guidance"]["recommended"], ["reflections", "bounce"])
        follow = send(pick=["occlusion"], images=True)
        self.assertEqual(len(follow["inline_images"]), 1)
        self.assertEqual(follow["inline_images"][0]["choices"], ["occlusion"])
        self.assertEqual(base64.b64decode(follow["inline_images"][0]["data"]),
                         (ROOT / "assets/comparisons/occlusion.jpg").read_bytes())
        self.assertNotIn("implementations", follow)
        for invalid in (dict(discover=1), dict(discover=True, project="."), dict(discover=True, memory={}),
                        dict(pick=["../private"]), dict(pick=["buffer"]), dict(images=1),
                        dict(pick=["2", "shafts"]), dict(guide=True, engine="godot", bundle=True)):
            with self.assertRaises(HTTPError) as caught:
                send(**invalid)
            self.assertEqual(caught.exception.code, 422)
            caught.exception.close()
