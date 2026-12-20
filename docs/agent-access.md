# Connect an agent

Start with the [standalone mentor](../skills/gamedev-translator/SKILL.md) if you only need conversational guidance. When connected tools can help a project decision, use `answer` with `guide: true` and `discover: true`. Teach one interaction and one test from `discovery`. Keep settings, memory, local captures and traces on the developer’s machine. See the [project workflow](studio.md).

For a connected online agent, use the [online gateway](online.md) through MCP or JSON. Send only the short gameplay description to `vocabulary` for naming. Use `answer` with the full constraints, an engine and `bundle: true` for a proposed implementation with runnable tests. Resolve open questions before using any source. The server can forward vocabulary questions to Codex. Use `offline: true` to keep a lookup on the translator host.

For one game, run `python install.py "../My Game"` from the translator checkout and start a new agent session in your game folder. The [installer](install.md) adds the instructions to `AGENTS.md`. The [field guide](guide.md) works offline. For another client or a shared installation, use the options below.

## Show a feature as the developer describes it

Use the [teaching workflow](../PROMPT.md) for **any term**. The agent supplies the example when the catalog has no picture. A developer can say “When guards lose sight of me, they should still look for me.” Verify that **Last known position** fits. Start from the sighting test in the selected component and demonstrate the consequence in chat.

> **Original example.** At 0 seconds the guard sees you at the corner. At 1 second you turn behind a wall. At 3 seconds you hide in a room. With live tracking the guard heads straight to the room. With last known position the guard checks the corner first. How long should it search before returning to patrol?

For an unsupported match, try a different description or look up a candidate technical name. If a term is still uncertain, explain the behavior without claiming the catalog confirmed it. For a real example use scoped evidence or a web source the agent can inspect and cite. Keep private context off the web. When offline or asked for text, use a worked comparison like the one above. Only send `guidance.choices` IDs through `pick`. Resolve ordinary clarification with a fresh query. If the compact guide misses a requested feature, repeat the full request without `guide` or `pick` or call `systems`. For compound requests use `architecture.mechanisms`, interactions, tests, exclusions and open questions.

Stay in the conversation. For a feature the developer is still choosing, pass the full request to `answer` with `guide: true`. Keep source files, project paths and unrelated history local. A coding agent with access to the game can inspect the active camera, render settings or controller first. Use those facts to explain which choice fits.

> **Developer** — I want better reflections and lighting, like a big-budget game.
>
> **Agent** — What should players notice? **1** Lanterns reflected on the wet floor. **2** Shafts of light in the air. **3** Darker contact areas under crates. **4** Warm light reaching into shade. **5** Softer edges on cast shadows. I'd try 1 and 4 first for wet surfaces and a brighter interior. Which changes fit your scene?
>
> **Developer** — Keep 1, add 3, and leave the shadows sharp.

Repeat the original request with `pick: ["reflections", "occlusion"]`. Keep “leave the shadows sharp” in the conversation and in the eventual implementation request. The agent should explain screen space reflections and ambient occlusion separately. Pan until the reflected object leaves the frame. Then check whether the crate looks grounded without getting a dark halo. Discuss mitigations and cost before editing.

- A guided response has `status: "guide"` and a compact `guidance` object. Use the ordered choices, recommended IDs, evidence and follow-up question. Repeat the original query for selection. The server stores no conversation. If you reorder choices for the user, send the corresponding IDs. Invalid selections fail rather than silently adding effects.
- Show one or two native pictures or use the supplied illustration paths relative to a trusted checkout. Use captions if the client cannot display them. The paired presets show parameter changes and are labeled A and B. Original illustrations are separate from real game references. The linked comparison frames in `game_comparison` come from NVIDIA's graphics guides. Opening an external frame contacts its publisher. The translator fetches none of them.
- For CLI use `python -B answer.py "better lighting and reflections" --guide --json`, then repeat with `--pick reflections --pick occlusion`. Use `--text-only` or `images: false` to omit image metadata. Without a guidance match, the regular answer is available for clarification. For a confirmed implementation, use the regular tool without guide or pick.
- If the developer asks for interactive controls, run `python -B local_host.py --lesson fog --open --json` with a verified lesson ID from a trusted local copy. Keep the process handle and share the verified URL. Reuse your live session for later lessons. On remote shells, provide the local command. Never open a browser on the gateway.

For a standalone match use `python -B local_host.py --request "muffled sound behind walls" --open --json`. Use `--request -` for one line on standard input to avoid putting private wording in command history. The matching uses curated phrases. Unknown or tied requests exit without starting a server. Browser links contain the selected example only. Omit `--open` to get a link without launching a browser.

Focused experiments start from the supplied A/B presets. **Show full controls** reveals tuning and measurements. These temporary edits leave normal lab settings alone. Use **Save to handoff** to keep a comparison explicitly. The fog lesson has its own copyable brief.

## Open an interactive page on localhost

Ask your coding agent **“Start Motion Lab on my machine and send me the link.”** The agent needs a local shell, Python 3.10+ and a trusted copy of the translator. Use a checkout, an [extracted ZIP](https://github.com/2kew/gamedev-expert-prompt/archive/refs/heads/master.zip) or the installed `tools/game-dev-translator` folder. The browser pages work without a gateway, account or extra packages.

From that folder, run this as a managed process that stays alive while the user works.

```sh
python -B local_host.py --page motion --json
```

| Page | Value for `--page` |
|---|---|
| Field guide | `guide` (default) |
| Game profiles | `games` |
| Build brief designer | `designer` |
| A/B experiments | `labs` |
| Reference finder | `references` |
| Motion Lab | `motion` |

1. Read the first output line as JSON. Check that `url` responds with HTTP 200 and share that exact link. Keep the process handle. The same line includes `pages` with all six links, `pid` and `port`. Reuse that process for other pages from the same copy.
2. To stop, use Ctrl+C or stop your managed process tree. Verify the listener closed. A Windows virtual environment can wrap the serving interpreter, so the reported server PID may differ from the launcher's PID. Never kill an unknown listener to free a port. The server stops after 120 minutes without a successful GET or HEAD request. Editing a draft may send no requests. For a long session, start with `--idle-minutes 0` and stop manually.
3. For a manual launch, omit `--json` to print just the link. If your shell runs on a remote agent host, give the user the command to run on their own computer. A loopback link on another computer won't reach their browser.

The server binds only to `127.0.0.1` and serves a fixed list of browser files. Other programs on that machine can reach it. It has no login, project file API or upload endpoint. Use separate browser profiles for different people on one device.

The default port is `8765`. If busy, the launcher chooses a free port. Use `--port 0` for a separate session or `--port 8765` to require that exact port. Saved lab comparisons and designer briefs belong to a browser profile and origin. Reopen the same host and port in that profile to access them. A different port or a file opened directly from disk has separate storage. **Copy or download a field guide draft before closing its tab.** That draft lasts only for the tab session.

## Start with a folder in your game

[Download the ZIP](https://github.com/2kew/gamedev-expert-prompt/archive/refs/heads/master.zip), extract it into your game's `tools/` directory and rename the extracted folder to `game-dev-translator`. The path from the **game root** to the lookup script should now be `tools/game-dev-translator/gamedev.py`. Keep the folder outside game assets and exported builds.

For Godot projects, place an empty [`.gdignore`](https://docs.godotengine.org/en/stable/tutorials/best_practices/project_organization.html) in `tools/game-dev-translator/` to keep the editor from importing the translator's assets.

For one updatable installation across several games, run this once in a separate tools directory and follow the MCP setup below.

```sh
git clone https://github.com/2kew/gamedev-expert-prompt.git game-dev-translator
```

Append this block to your existing project instructions. Keep the rest of that file intact. You can also paste it into an agent conversation.

```text
For game design, graphics, audio and technical game development requests, read
tools/game-dev-translator/skills/gamedev-translator/SKILL.md.
Help me compare outcomes in chat and refine the one I choose. Check what else
could change in this game. Keep my exclusions. Edit only when asked to build.
```

| Agent | Where to put the block in your game |
| --- | --- |
| [Codex](https://developers.openai.com/codex/guides/agents-md/) | `AGENTS.md` at the root, or the active `AGENTS.override.md` if present |
| [Claude Code](https://code.claude.com/docs/en/memory) | `CLAUDE.md` at the root, or `CLAUDE.local.md` for a personal setup |
| [Cursor](https://cursor.com/docs/context/rules) | `AGENTS.md` at the root |
| File-enabled chat | Paste [PROMPT.md](../PROMPT.md) and attach a [topic table](../vocabulary/README.md). Include the relevant [reviewed files](../README.md#browse-the-database) for deeper guidance. |

Start a fresh session in the game. Try *“Use Game Dev Translator. My feet float on uneven stairs. What should I ask for? Tell me which record you found and leave the code alone.”* The agent should find **Foot IK** in the action table, explain how the feet could reach the steps and compare Foot locking. For **landing recovery**, it can also retrieve the reviewed graph.

To check the paths yourself, run these from the game root with Python 3.10+. Use `python3` if that is your interpreter's name. All three commands use the standard library. A file-only agent can read the Markdown and JSON directly.

```sh
python tools/game-dev-translator/vocabulary.py search "feet on stairs" --offline --limit 1
python tools/game-dev-translator/vocabulary.py search "god rays" --offline --limit 1
python tools/game-dev-translator/gamedev.py graph "slow down when I land" --engine godot
```

## Share one installation across projects with MCP

MCP lets an agent ask a local process for matching records. Each teammate sets up their own copy and connects it in the client they use for the game. A server registered in the translator's project alone won't give every other project access.

### Set up the translator

The tested Windows setup used Python 3.12 and 3.14, MCP 1.30.0 and FastEmbed 0.10.0. The model cache used `Qdrant/all-MiniLM-L6-v2-onnx` revision `d13954661f83248295ba75c1ed411eef3b7b936e`. The optional installer allows compatible package releases, and a fresh model download may retrieve a newer revision.

From the project folder, with Python 3.10 or newer:

```sh
python -m venv .venv-agent
.venv-agent/Scripts/python -m pip install -r requirements-agent.txt
.venv-agent/Scripts/python semantic.py prepare
```

On macOS and Linux the folder is `.venv-agent/bin`. The last command downloads the `sentence-transformers/all-MiniLM-L6-v2` model, about 90 MB, into `.local/models`. Skip it if you don't want search by meaning. The other tools work without it.

On Windows, use a short installation path for the optional model, such as `C:/tools/game-dev-translator`. If a prepared model still appears missing in a deeply nested project, the cache path may be too long.

### Connect it from the game

Use the **absolute** paths to the translator's virtual environment interpreter and server script. Replace both example paths. Keep machine-specific paths local. Merge entries into existing configuration, preserving other servers.

For [Claude Code](https://code.claude.com/docs/en/mcp), the project file is `.mcp.json`. This shape also works for clients that accept an `mcpServers` object.

```json
{
  "mcpServers": {
    "gamedev-translator": {
      "command": "C:/path/to/repo/.venv-agent/Scripts/python.exe",
      "args": ["C:/path/to/repo/translator_mcp.py"]
    }
  }
}
```

For [Codex](https://developers.openai.com/codex/mcp/), use `.codex/config.toml` in a trusted project or your own `~/.codex/config.toml` for access across projects.

```toml
[mcp_servers.gamedev-translator]
command = "C:/path/to/repo/.venv-agent/Scripts/python.exe"
args = ["C:/path/to/repo/translator_mcp.py"]
```

For a client with a server form, select **stdio**, name it `gamedev-translator`, use the Python path as the command and supply the script path as one argument. The client launches it. Reconnect and look for the eleven tools below. When the installation lives outside the game, use this project instruction in place of the folder-specific block.

```text
Use gamedev-translator. For exploration use answer with guide=true.
Show numbered choices and examples in chat. If a picture is missing, use a verified source when allowed or make a small original demonstration.
Use pick only for guidance.choices. Carry my exclusions forward and
open a separate lab only if I ask. For naming use vocabulary. For gameplay details use search,
then graph, plan or compose for reviewed terms. Try vocabulary for missing
names and label those suggestions as tentative. Compare the options
in plain language, keep my exceptions and check this project's code.
```

## Tools

| Tool | Use it for | Arguments |
| --- | --- | --- |
| `answer` | First pass combining definitions, sources, alternatives, project-independent checks and glossary guidance | `query`, optional `guide`, `pick`, `images`, `engine` and `bundle` |
| `systems` | Connected rules, event flow, build order, constraints and acceptance checks | `query` |
| `profile` | Documented game features, design interpretations and unknowns by title or Steam AppID | `query`, optional `limit` 1 to 20 |
| `implementation` | Find portable gameplay code. An exact ID with an engine returns code and cases | `query`, optional `engine`, `bundle` and `limit` 1 to 20 |
| `search` | Shared words, a term name or an exact game title | `query`, `limit` 1 to 20 |
| `semantic_search` | Wording that shares few words with any term | `query`, `limit` 1 to 20 |
| `graph` | Prerequisites, exceptions, alternatives, engine advice and tests | `query`, `depth` 1 to 3, `engine`, `to` |
| `plan` | A worked build plan | `query` |
| `compose` | [Combine mechanics](compose.md), rule out IDs and check priorities | `query`, optional `engine`, `include` and `exclude` lists of up to 12 IDs each |
| `vocabulary` | Definitions, implementation ideas, tests, comparisons and optional technical notes | `query`, `limit` 1 to 20, `example_offset` from 0, optional `offline` |
| `atlas` | A named concept, A/B plan and typed links or a path to another concept | `query`, optional `to`, `example_offset` from 0 |

Use `atlas` or `python atlas.py show "Light shafts"` for a named term's experiment and connections. Use `python atlas.py path "Impact speed" "Landing recovery"` to trace interactions. Only an explicit requirement implies a dependency. Keep A/B settings provisional. A game example supports its stated observation only. MAME records describe emulated configurations. For paged examples, repeat the same vocabulary or atlas query with `example_offset` set to `next_offset`. For comparisons, try `labs/index.html`. For screenshots or clips, `references/index.html` can compare local frames and suggest hypotheses. Pixels alone cannot identify the implementation.

For a game title, `answer` offers the linked terms. For a request, separate `reviewed` records and their direct examples from `related_example`, editorial `glossary` entries and any remaining tentative `candidates`. A glossary-only response has status `glossary`. A mixed feature can include both a mechanics brief and glossary results. Read the brief's questions, exclusions and conflicts. Only the CLI accepts project paths. For example, run `python tools/game-dev-translator/answer.py "visible flashlight beam" --project .` from the game root.

`graph` and `plan` return the same JSON as the commands with `--json`. The reviewed `search` and `semantic_search` tools replace the long plan with `has_plan`. In local mode the separate `vocabulary` tool returns `status: "glossary"` with `term`, `topic`, `request`, `source`, `definition`, `implementation`, `check` and `related`. Older two-column tables return `baseline`. Results containing both kinds return `mixed`. An optional `note` adds `aliases`, `phrases`, `definition`, `try`, `check`, `compare` and an engine reference in `url`. A glossary entry can have an `examples` array. Each example includes `game`, `kind`, `observation`, `url`, `locator` and `reviewed`. Cite the specific example and keep the edition, mod or tool in scope. Glossary rows do not have graph IDs. Queries are limited to 500 characters, and unknown or mistyped arguments are refused.

You can also search by meaning from a terminal:

```sh
.venv-agent/Scripts/python semantic.py search "villagers remember gifts I gave them" --limit 3
```

Each result shows `matched`, the text that fitted best, and `score`, its similarity from 0.3 to 1. Anything lower is left out. A high score is not proof: “slow down when I land a hit” sits close to “slow down when I land.” Negation is ignored, as in ordinary search. Matching games are listed separately, with every term linked to them.

## Staying current

Every call reads the published game and term files again. The tools `answer`, `graph` and `compose` also load `data/graph.json`. Search by meaning processes only the text that changed. Restart after updating the Python files or installing the packages. A request during a multi-file edit can see a mixture of older and newer records or encounter a validation error. Retry after the update finishes.

`atlas`, `answer` and `vocabulary` can read the [glossary tables](../vocabulary/README.md). Proposals and research queues are excluded from lookup. The tools cannot modify the catalog. Replace ZIP snapshots manually to update them. Keep the project instruction pointing at the same folder.

## Privacy and hosting

Local search runs on the server. `semantic.py prepare` downloads the optional embedding model. When configured, `vocabulary` can send the query and public catalog data to ChatGPT through Codex. The online gateway accepts authenticated agent calls through a private HTTPS proxy. Your agent still sends its conversation, including tool results, to its own model provider.

The default connection is stdio, with no open port. To share one running server between clients on the same computer:

```sh
.venv-agent/Scripts/python translator_mcp.py --transport streamable-http --port 8000
```

Connect to `http://127.0.0.1:8000/mcp`. It accepts connections from this computer only and has **no login**, so any program on it can read the vocabulary. To reach it from elsewhere, use an SSH tunnel with the same port number, or an authenticating proxy that sets the `Host` header to `127.0.0.1:8000`. Don't publish the port directly.

## Test

```sh
.venv-agent/Scripts/python -m unittest discover -s tests
```

Without the optional packages the MCP tests are skipped. No test downloads anything.
