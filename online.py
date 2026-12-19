"""Authenticated agent gateway for the loopback side of an HTTPS reverse proxy."""
import asyncio
import hmac
import json
import re

import codex_lookup

MAX_BODY = 64 * 1024


async def _reply(send, status, value):
    payload = json.dumps(value, ensure_ascii=False, allow_nan=False).encode("utf8")
    headers = [(b"content-type", b"application/json; charset=utf-8"),
               (b"cache-control", b"no-store"), (b"content-length", str(len(payload)).encode())]
    if status == 401:
        headers.append((b"www-authenticate", b"Bearer"))
    await send({"type": "http.response.start", "status": status, "headers": headers})
    await send({"type": "http.response.body", "body": payload})


def gateway(server, port, token):
    """Share one tool registry and validation path across MCP and plain JSON clients."""
    if not token or not re.fullmatch(r"[A-Za-z0-9_-]{32,256}", token):
        raise ValueError("Set GAMEDEV_MCP_TOKEN to a random URL-safe secret of 32 to 256 characters.")
    expected = token.encode("ascii")
    hosts = {f"{host}:{port}".encode() for host in ("localhost", "127.0.0.1")}
    mcp = server.streamable_http_app()

    async def app(scope, receive, send):
        if scope["type"] == "lifespan":
            return await mcp(scope, receive, send)
        if scope["type"] != "http":
            return await send({"type": "websocket.close", "code": 1008})

        def values(key):
            return [v for k, v in scope["headers"] if k.lower() == key]

        host = values(b"host")
        if len(host) != 1 or host[0] not in hosts:
            return await _reply(send, 421, {"error": "Invalid proxy host"})
        if values(b"origin"):
            return await _reply(send, 403, {"error": "Use a server-side agent client"})
        auth = values(b"authorization")
        kind, _, secret = (auth[0] if len(auth) == 1 else b"").partition(b" ")
        if kind.lower() != b"bearer" or not hmac.compare_digest(secret, expected):
            return await _reply(send, 401, {"error": "Bearer token required"})
        path, method = scope["path"], scope["method"]
        if scope.get("query_string"):
            return await _reply(send, 400, {"error": "Send arguments as JSON"})
        if path == "/v1/tools" and method == "GET":
            tools = await server.list_tools()
            return await _reply(send, 200, {
                "instructions": server.instructions,
                "tools": [tool.model_dump(mode="json", by_alias=True, exclude_none=True) for tool in tools]})
        if path != "/mcp" and not path.startswith("/v1/tools/"):
            return await _reply(send, 404, {"error": "Unknown route"})
        if method != "POST":
            return await _reply(send, 405, {"error": "POST required"})
        media = values(b"content-type")
        if len(media) != 1 or media[0].split(b";")[0].strip().lower() != b"application/json":
            return await _reply(send, 415, {"error": "Expected application/json"})
        body = bytearray()
        loop = asyncio.get_running_loop()
        deadline = loop.time() + 15
        while True:
            try:
                event = await asyncio.wait_for(receive(), deadline - loop.time())
            except asyncio.TimeoutError:
                return await _reply(send, 408, {"error": "Request body timed out"})
            if event["type"] == "http.disconnect":
                return
            if len(body) + len(event["body"]) > MAX_BODY:
                return await _reply(send, 413, {"error": "Request too large"})
            body.extend(event["body"])
            if not event.get("more_body"):
                break
        if path == "/mcp":
            pending = True

            async def replay():
                nonlocal pending
                if pending:
                    pending = False
                    return {"type": "http.request", "body": bytes(body), "more_body": False}
                return await receive()

            # Credentials belong to this gateway. They are never tool input.
            headers = [(k, v) for k, v in scope["headers"] if k.lower() != b"authorization"]
            return await mcp(dict(scope, headers=headers), replay, send)
        name = path.removeprefix("/v1/tools/")
        if name not in {t.name for t in await server.list_tools()}:
            return await _reply(send, 404, {"error": "Unknown tool"})
        try:
            arguments = json.loads(body.decode("utf8"))
            if not isinstance(arguments, dict):
                raise ValueError
        except (ValueError, RecursionError):
            return await _reply(send, 400, {"error": "Expected a JSON object"})
        try:
            result = await server.call_tool(name, arguments)
        except Exception as exc:
            # FastMCP wraps tool exceptions, retaining the original cause.
            while exc.__cause__ is not None and not isinstance(exc, codex_lookup.LookupError):
                exc = exc.__cause__
            if isinstance(exc, codex_lookup.Busy):
                return await _reply(send, 429, {"error": "Codex busy. Retry later or use offline=true."})
            if isinstance(exc, codex_lookup.LookupError):
                return await _reply(send, 503, {"error": "Codex unavailable. Retry or use offline=true."})
            return await _reply(send, 422, {"error": "Tool call failed. Check the tool schema and server configuration."})
        if isinstance(result, tuple):
            blocks, result = result
            # JSON clients opt into binary data explicitly. MCP clients receive
            # native image blocks without copying base64 into model-facing text.
            if name == "answer" and arguments.get("images") is True and isinstance(result, dict):
                pictures = [{"mimeType": block.mimeType, "data": block.data}
                            for block in blocks if block.type == "image"]
                if pictures:
                    for picture, meta in zip(pictures, result["guidance"]["image_order"]):
                        picture.update(meta)
                    result = {**result, "inline_images": pictures}
        if not isinstance(result, dict):
            return await _reply(send, 500, {"error": "Expected a structured tool result"})
        return await _reply(send, 200, result)

    return app
