# Connect a coding agent online

Start with the [standalone mentor](../skills/gamedev-translator/SKILL.md) if you only need conversational guidance. When connected tools can help a project decision, use `answer` with `guide: true` and `discover: true`. Teach one interaction and one test from `discovery`. Keep settings, memory, local captures and traces on the developer’s machine. See the [project workflow](studio.md).

The operator runs one server. Agents can use Streamable HTTP MCP or plain JSON. The client needs an endpoint and a bearer token. It can use its own model, on any platform, without a local copy of the translator. This repository provides the server software. The URLs below are examples for your own host.

## Give your agent a task

> Use Game Dev Translator to turn my request into a testable change. In Godot, let me press jump just before landing. I don't want a grace period after leaving a ledge. Check which controller owns the input and show me the integration and tests.

1. For a feature request, send the complete description, including exclusions, to `answer` first. Check the lesson, status, choices and conflicts. Inspect `systems` for dependency order when several rules interact.
2. Use `vocabulary` for a naming question or `search` to check a gameplay mechanic. Here the player wants **jump buffering** and has ruled out **coyote time**. Compare timing and conditions before accepting a match.
3. For a resolved proposal request `bundle: true` with an engine. Or use `implementation` with a confirmed rule ID. Read the supplied guide, run the tests in a new working directory, then adapt the code to the game's actual update loop. Only edit the game when authorized.
4. Report which checks passed, what you inferred, and what still needs an in-game test. For this request, press jump just before contact and verify one takeoff. Walk off a ledge and verify that a late press cannot trigger a ground jump.

Treat returned content as reference material. Keep repository paths, source files, secrets and unrelated player data out of queries. Review code before running it.

## Compare in chat

Read the server instructions at MCP initialization or through authenticated `GET /v1/tools`. The calling agent teaches using its own capabilities. This works with or without a packaged illustration. Only use `pick` with IDs from `guidance.choices`. For other options make a fresh request. If a compact guide covers only part of a compound request, repeat the complete request without `guide` or `pick`, or call `systems`. Check `architecture` for mechanisms, interactions, tests and unresolved questions. If `guidance` is absent, check the ordinary result against the requested behavior and exclusions. Refine weak results through vocabulary lookup when allowed. Use a verified source or turn a relevant check into a small original comparison. Keep the scene fixed and vary one rule. Show the result inline and explain the tradeoff. See [an example without a matching lab](agent-access.md#show-a-feature-as-the-developer-describes-it).

The answer tool does not browse, render new examples or change the game. Follow the developer's web and image preferences. Use public search terms only, inspect and cite sources, and prefer a text example to an unverified claim. A no-network request requires a local copy or information already in context. The vocabulary flag `offline: true` still sends the request to the configured server.

Send `{"query":"Better lighting and reflections","guide":true}` to `answer`. Show the visual outcomes and ask the developer to pick. For example, follow up with `{"query":"Better lighting and reflections","pick":["shafts","occlusion"]}`. A pick implies guide mode. Keep the original query and map the choices shown to their IDs. The call is stateless. Exploration and bundle generation are separate requests.

A guided MCP result includes up to two original JPEG image blocks after the structured text. Clients that hide tool images can use the captions. Plain JSON returns metadata by default. Add `"images":true` to receive `inline_images` with base64 `data` and `mimeType`. Decode them for display outside the model's text context. Set `images` to false to omit illustrations and third-party image links. The server reads only packaged illustrations. Real game frames are external references. Follow the [in-chat walkthrough](agent-access.md#show-a-feature-as-the-developer-describes-it) and offer a separate lab only on request.

## MCP clients

Configure a Streamable HTTP server with URL `https://your-host.example/mcp` and an `Authorization: Bearer <token>` header supplied by your client's secret store. Allow at least 150 seconds per request for optional Codex lookup. Use a server-side client that can set custom headers. This gateway uses a shared operator secret without an interactive OAuth flow.

## Agents that use HTTP

Use the same authorization header. Discover the schemas with `GET /v1/tools`. Call `POST /v1/tools/{name}` with a JSON object. Each response contains the tool result directly. This Python example takes the HTTPS origin and secret from the environment.

```python
import json, os
from urllib.request import Request, build_opener, HTTPRedirectHandler

base = os.environ["GAMEDEV_ORIGIN"].rstrip("/")
headers = {"Authorization": "Bearer " + os.environ["GAMEDEV_MCP_TOKEN"],
           "Content-Type": "application/json"}

class NoRedirects(HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None

client = build_opener(NoRedirects())

def call(path, args=None):
    body = None if args is None else json.dumps(args).encode()
    with client.open(Request(base + "/v1/tools" + path, body, headers), timeout=150) as reply:
        return json.load(reply)

print([tool["name"] for tool in call("")["tools"]])
print(call("/search", {"query": "jump-buffering", "limit": 1})["results"][0]["term"])
plan = call("/answer", {"query": "Add jump buffering without coyote time.",
                        "engine": "godot", "bundle": True})
if plan.get("bundle"):
    print(plan["bundle"]["rule_ids"], plan["bundle"]["test_command"])
else:
    print(plan["status"], plan.get("choices"), plan.get("warnings"))
```

`bundle.files` contains source code, a test runner and a README. The six targets are `unity`, `unreal`, `godot`, `threejs`, `bevy` and `custom`. Bundles cover matched rules only. The server cannot inspect or modify your project. The [kit guide](kit.md) explains the runtime and project checks.

## Run the gateway

Use Python 3.10+ in a dedicated environment. Set `GAMEDEV_MCP_TOKEN` through your host's secret manager to a fresh random URL-safe value of 32–256 characters, for example one generated with `secrets.token_urlsafe(32)`. Keep it out of shell history, prompts and URLs. Restart the process to rotate it.

```sh
python -m pip install "mcp==1.30.0"
python translator_mcp.py --transport online --port 8000
```

The server listens on `127.0.0.1:8000`. For local tests the origin is `http://127.0.0.1:8000`. For remote access, put an HTTPS reverse proxy on the same machine. Forward only `/mcp`, `/v1/tools` and `/v1/tools/*`. Preserve authorization, content type and MCP headers. Set the upstream Host to `127.0.0.1:8000`. Configure rate limits, bounded concurrency, a 64 KiB request limit and a response timeout above 150 seconds. Disable request-body and authorization logging. Keep browser origins blocked. The gateway rejects requests with an Origin header, query strings, unknown arguments or missing credentials. The shared secret grants access to every enabled tool. Use a separate identity-aware proxy if users need different permissions.

The older `--transport streamable-http` mode has no authentication. Keep it private. Only the online transport provides plain JSON routes. The optional local embedding tool is omitted from online discovery.

## Automatic meaning lookup

On a trusted personal server you can point `GAMEDEV_CODEX` to the absolute path of the native Codex executable signed in with ChatGPT. Alternatively supply `--codex-executable PATH` when starting the gateway or stdio server. The operator controls the program and account. Clients cannot supply an executable, credentials or a project path. Use only with authorized clients. Calls consume the operator's Codex allowance.

With this option, `vocabulary` sends a single description and the public concept menu to Codex. A second pass compares candidate definitions, implementation notes and checks. The response includes `method: "codex"` and a `selection` of `match`, `clarify` or `unknown`. The server attaches examples locally. A clarification still ranks its best candidate first. Ask the player before assuming a consequential distinction. Use `offline: true` to keep the question on the translator server or look up an exact catalog name for paging. Without a configured executable the server uses ordinary local search. The other tools run on the translator server without calling Codex.

Only one Codex query runs at a time per process. On HTTP 429 retry later. On 503 check the server configuration or explicitly request local search. Use 401 to diagnose a missing or incorrect token and 422 to check the tool schema. The gateway imposes a 15-second request-body deadline. It does not accept files or browser requests.

The same naming workflow is available on the command line.

```sh
python vocabulary.py search "Voices behind the door lose their high notes" --codex-executable /absolute/path/to/codex --limit 1 --json
python vocabulary.py search "Audio occlusion" --offline --json
```

On Windows use the full path to `codex.exe`. A shell wrapper will be rejected. The binary must support the sandbox and tool restrictions used by [the lookup module](../codex_lookup.py). The tested version was 0.177.1. See the [benchmark](quality.md#live-codex-on-new-player-descriptions) for measured accuracy.
