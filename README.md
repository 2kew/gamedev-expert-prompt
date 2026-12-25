<img src="assets/icon.svg" width="56" height="56" alt="">

# Game Dev Translator

Tell your coding agent what feels wrong, even if you don't know the term. Compare options in chat, choose a direction and refine one detail without losing the parts of your game you like.

## Try options inside your own game

Tell your agent *"my sword hits feel weak"*. It puts two to four playable versions into your running game. Press `]` to switch between them mid-fight. Keep the knockback from one and the freeze from another, turn one down a bit, then type *"love the freeze, lose the camera shake"* without leaving the game. The agent gets the exact values you were playing and answers with new versions. When you like one, it becomes ordinary code and everything else is removed.

![Three versions of a sword hit in a running game, with the parts you can keep](assets/takes.png)

Paste this in a coding agent that has your game open. It needs Node 18 or newer.

```text
Clone https://github.com/2kew/gamedev-expert-prompt outside my game and follow
skills/takes/SKILL.md in it. Let me play the options in my own game.

My sword hits feel weak.
```

This is called [Takes](skills/takes/SKILL.md). To keep it, copy the `skills/takes` folder into your agent's skill directory. It is best for questions of taste, such as feel, timing, camera, light and sound. Bugs and settled numbers don't need it.

| Your game | Status |
| --- | --- |
| Browser | Tested in Chrome with plain JavaScript games. Not yet tried with a real Three.js or Phaser project |
| Godot 4.3 and newer | Tested on 4.3 and 4.8 for Windows |
| Unity 6 | **Not yet run inside the Unity Editor.** The code compiles and its logic is tested outside it |

## Use it from a coding agent

Paste this once in a chat with an agent that can read links. Replace the example with your own request.

```text
Use https://raw.githubusercontent.com/2kew/gamedev-expert-prompt/master/llms.txt
as my game development mentor for this project. Show me the difference in
chat, help me choose, and flag what else could change before we edit.

My character keeps sliding after I let go. I like how jumping feels.
```

**What a useful reply sounds like**

> Run toward a line and let go on the line. Do you want to stop almost on it or take one more step? That's ground deceleration. For example, at 6 m/s with constant braking, a 200 ms stop takes 60 cm. A 100 ms stop takes 30 cm. I'd try the shorter stop first. If hits use the same braking code, shortening the stop could also weaken knockback.

**You can refine it in your own words.** "Halfway between those. Leave jumping and enemy hits alone."

> Try 150 ms, about 45 cm at that speed. Change only grounded movement after release. Compare the stopping mark, a running jump and the distance a hit pushes you. Those numbers are illustrative until we check your controller.

### Choose how to use it

- **One conversation.** Share the link above or paste [the instructions](llms.txt). The agent can teach from its own knowledge. A website and server are optional.
- **A reusable skill.** Copy the [gamedev-translator folder](skills/gamedev-translator) into a skill directory your client supports. Or run `python install.py "../My Game" --skill-only` from this checkout for a game whose agent reads `AGENTS.md`. Start a fresh session. The [skill](skills/gamedev-translator/SKILL.md) works by itself.
- **Optional tools.** Connect [MCP or JSON](docs/agent-access.md) for sourced examples, comparisons and system relationships. Use the [full local install](docs/install.md) for project checks, opt-in memory and measurement tools. Tell the agent "no web" to keep the work local or "text only" to skip images.

For another example, ask what a guard should do after losing sight of you. Hide on the left, then replay and hide on the right. A guard who remembers where you vanished should check the **same corner** both times. See the [two routes and the design choice](docs/inline.md#guards-give-up-as-soon-as-i-hide). Your agent can make a comparison like this on demand even when the catalog has no matching lesson.

### Make the advice specific to your game

Ask your agent to **check my project, explain one hidden interaction and show how we could test it**. For example, a dodge may protect the player during a strike while leaving their own swing uninterrupted. Test an input halfway through the swing, then on the first free tick.

```sh
python -B answer.py "AAA lighting and reflections in my kitchen" --guide --project "../My Game"
python -B answer.py "Dodge roll" --guide --discover
```

The [project workflow](docs/studio.md) connects local settings and optional [shared decisions](docs/game-memory.md) with [12 sourced design recipes](docs/recipes.md). Agents can compare [combat and frame measurements](docs/diagnostics.md) or, with explicit permission, [capture two views of a trusted Godot scene](docs/game-preview.md). The [paired benchmark](docs/agent-benchmark.md) measures how much the guidance helps.

### Optional connected lookup

For interactive lookup and code generation, connect through [authenticated MCP or plain HTTP](docs/online.md). A coding agent needs the operator’s URL and token. It can use its own model and work without a repository checkout. The server can optionally use Codex to name a behavior from a description.

Try **“Remember my jump input until I land, but don’t let me jump after stepping off a ledge.”** Have the agent confirm those timings, then call `answer` with **“Add jump buffering without coyote time”**, `engine: "godot"` and `bundle: true`. The result includes source, a test runner and integration guidance.

The automatic Codex lookup ranked the expected concept first on [232 of 240 independently written descriptions](docs/quality.md#live-codex-on-new-player-descriptions). This repository includes the gateway software and setup instructions. You supply the host.

## Make the choice in chat

> Use Game Dev Translator. I want better reflections and lighting. Show me what would change in my scene before we edit anything.

The agent checks the relevant scene and render settings if it has access, explains a short list of effects and shows comparisons in the conversation. You can answer **“I want the light shafts and the shadows under objects.”** The agent can then explain volumetric lighting and ambient occlusion, compare their costs and propose a test. It can cite a real game separately from the illustration.

![Original demonstration of wet reflections. Compare the lanterns on the floor.](assets/comparisons/reflections.jpg)

For a local copy, try the same conversation from the command line.

```sh
python -B answer.py "Better lighting and reflections" --guide
python -B answer.py "Better lighting and reflections" --pick shafts --pick occlusion
```

[Agent setup and chat examples](docs/agent-access.md#show-a-feature-as-the-developer-describes-it) cover the MCP and JSON equivalents, text-only clients, and how to ask for an interactive experiment. Try “make my jumps more forgiving” to compare input timing, or “I want fog” to compare visibility. The [four-way fog lesson](labs/fog.html) and 105 focused experiments are optional.

## Start in the field guide

Ask your coding agent **“Start the interactive labs on my machine and send me the link.”** An agent with a local shell can [launch any of the six pages](docs/agent-access.md#open-an-interactive-page-on-localhost). To start the guide yourself, run `python local_host.py` in the translator folder and open the printed URL. Press Ctrl+C to stop it. Python 3.10+ is enough.

[Download the ZIP](https://github.com/2kew/gamedev-expert-prompt/archive/refs/heads/master.zip), extract it and open [index.html](index.html) in a browser. No server or account is needed.

Try **Land heavily without losing speed**. Add Landing recovery to your brief, then open Land in Motion Lab. Set both braking rates to zero and adjust the knee bend. Compare the feel before handing your agent the Markdown brief.

Try **God rays** to find **Light shafts**. Follow **Volumetric lighting** under **Compare** to explore how to make a flashlight beam visible in dusty air. Add it to a brief to send your agent a proposed change, a test and an engine reference. The [field guide](docs/guide.md) keeps these suggestions separate from reviewed mechanics and observations about games like **Celeste**.

## From a game idea to a test

Suppose guards can follow your scent, rain washes it away and food can distract them. The [system planner](docs/systems.md) splits that request into rules, identifies which systems exchange events and gives you a build order. Leave out what rain does and the planner asks you to decide.

```sh
python systems.py "Guards follow my scent, rain washes it away and I can distract them with food."
python -m kit show rain-washout --engine godot
```

The [gameplay kit](docs/kit.md) includes 1,031 reusable rules with source code, numeric examples and integration advice for six engine targets. You supply the world state and connect the result to your game.

Open [System designer](designer/index.html) to write down the states, transitions and acceptance checks. It flags overlapping conditions and lets you review evidence before merging it. Use recovery JSON to move a draft between offline pages. Review it before sharing because it can contain private notes and measurements.

## Explore and compare

* Search the 505 profiles in [Games](profiles/index.html) for **Sekiro**. Follow the evidence for deflection and posture, compare it with the proposed playtest, then include one observation in a design. The [profile guide](docs/profiles.md) explains what the sources can establish.
* Open [Visual Labs](labs/index.html) and choose from 105 experiments, including 91 depth-tested 3D scenes. Play two versions side by side. Try changing the water level on a 3D terrain survey, comparing the same frame of two wave simulations or varying a camera setting. The nine original experiments keep their shortcuts. [Save the comparison](docs/labs.md) with your notes and export it for an agent.
* Open [Reference finder](references/index.html) to [compare frames](docs/references.md) from a screenshot or recording, or look up a game by name. The viewer processes media locally. A visual match is a hypothesis to test.
* Use the [design atlas](docs/atlas.md) to trace a connection or choose a test. Try `python atlas.py path "Impact speed" "Landing recovery"`. The original glossary includes 586 distinct A/B comparisons. The additional technical terms have shorter implementation notes and checks.
* Give [one request with constraints](docs/intent.md), such as “Give landings weight with no speed loss and let me jump immediately.” Add a trusted project path to get [engine-specific advice](docs/engines.md) for Unity, Godot, Unreal, Three.js, Bevy or a custom engine.

## Ask about your project

From this folder, try a request or a game title. Python 3.10+ is enough.

```sh
python answer.py "How do I add god rays in my forest?"
python answer.py "freeze the battle so I can give orders" --engine godot
python answer.py "visible flashlight beam" --project "path/to/game"
python answer.py "FTL" --json
```

The second request finds **Tactical pause**. Look at the linked game observations, then decide how input and time should interact in your game. The flashlight request suggests **Volumetric lighting** and explains how to distinguish the beam from a halo. Replace the example path with a trusted game root. The scanner reads local files without running the game. It may miss settings selected at runtime.

Agents can use the [read-only answer tool](docs/agent-access.md#tools) without access to project files. Check proposed rules against the player's exceptions. Glossary entries, nearby game examples and verified observations about the selected term are labeled separately.

For a naming question in Codex, use the [request-free glossary](skills/gamedev-translator/SKILL.md#name-a-behavior-with-codex). For example, try “How do I make a flashlight beam visible in dusty air?” Codex can compare likely concepts by their timing and effects before looking up examples. The [evaluation guide](docs/quality.md#blind-retrieval-with-codex) separates Codex results from offline word matching.

## Play with the controls in Motion Lab

[Download the ZIP](https://github.com/2kew/gamedev-expert-prompt/archive/refs/heads/master.zip), extract it and open [playground/index.html](playground/index.html) in a browser. Keep the folder together. The playground runs offline without an install.

1. **Play.** Use A/D or the arrow keys to move, Space to jump and J to strike the training targets. R restarts the course. P pauses. Touch controls appear on small screens and touch devices.
2. **Compare.** A starts on Quick fall, B on Floaty. Choose **Compare A & B** to watch both jump at half speed on a flat runway. Try a 100 ms tap and a full hold. The measurements use normal game time. Each profile starts at its own run speed.
3. **Mix.** Select A or B, choose a jump preset, then adjust one slider. Try Quick fall with more Apex hang. For a heavier landing without an extra brake, open Land, set both braking rates to zero and increase Knee bend.
4. **Hand it off.** Select **Build brief** to copy or download the active profile as Markdown. Give it to your agent along with the parts of the game you want changed. The agent can use the included catalog IDs to look up the mechanics.

The [playground guide](playground/README.md) covers the measurements, storage limits and tests.

## Use it in your own game

With Python 3.10 or newer, run this from the extracted translator folder. Replace the example path with your game root.

```sh
python install.py "../My Game"
```

This [installs the tools](docs/install.md) under `tools/game-dev-translator/` and adds a block to your game's `AGENTS.md`. Use `--dry-run` to preview. Start a fresh Codex session in the game and ask *“Slow down when I land unless I'm running fast or jumping high. Which systems need to agree?”*

To [compose a brief](docs/compose.md) yourself, run this from the game root. The [project scanner](docs/project.md) checks for Unity, Unreal, Godot, Three.js and Bevy markers and points to possible existing controllers, animation and input logic.

```sh
python tools/game-dev-translator/compose.py "slow down when I land unless I was running fast or jumped high" --project .
```

### Manual setup

1. [Download the ZIP](https://github.com/2kew/gamedev-expert-prompt/archive/refs/heads/master.zip). Extract it into your game's `tools/` directory and rename the extracted folder to `game-dev-translator`. Keep the scripts, data, vocabulary and skill together. You can use it offline.
2. Append the following to your agent's project instructions, or paste it into the chat for one session.

```text
For game design, graphics, audio and technical game development requests, read
tools/game-dev-translator/skills/gamedev-translator/SKILL.md.
Help me compare outcomes in chat and refine the one I choose. Check what else
could change in this game. Keep my exclusions. Edit only when asked to build.
```

3. Open the **game** project and ask *“My character should land heavily without losing speed. What would you change?”* A good answer separates the landing pose from braking, preserves momentum and checks whether the animation moves the character.

See [setup for Codex, Claude Code, Cursor and chat](docs/agent-access.md) for where to paste this, how to use one installation across games and how to verify a lookup.

## Evaluate and improve the catalog

The [two-turn mentor benchmark](docs/mentor-benchmark.md) separates the contribution of the skill from catalog lookup and checks how well a refinement survives the next reply.
The [kitchen collaboration pilot](docs/collaboration.md) tests whether an agent follows a developer's changing direction, protects gameplay and makes a precise edit without extra turns.

Run `python evaluate.py --strict` for retrieval and system checks, or `python quality.py --limit 5` to inspect five research leads. Both run offline. The [quality guide](docs/quality.md) explains how to interpret misses and optionally include local feedback.

## Browse the vocabulary

The [glossary](vocabulary/README.md) covers **10,919 terms across 688 topics**. Each entry includes a plain-language request, a definition, an implementation idea, a check, a comparison and at least one reviewed example. The [specialist glossary](vocabulary/specialists.md) covers subjects from light transport to quest design.

Open **Glossary** in the field guide to search by game. Try `python vocabulary.py search "Light shafts" --offline --limit 1` to see how moving branches affect sunbeams in Fallout 4. Use the source and locator to check what the example shows.

The glossary contains **120,935 observations across 40,324 game labels**. **5,524 terms** have examples from at least two games. The observations include 14,964 [emulated configurations](docs/arcade.md), 89,603 [advertised features](docs/storefront.md) and 10,956 [publisher descriptions of gameplay](vocabulary/patterns.md). The other 5,412 observations cover behavior, implementation and production. Labels can distinguish editions, mods and sample projects. See [how the evidence was checked](docs/evidence.md).

| I want to explore… | Start with… |
| --- | --- |
| Gameplay rules with two publisher examples each | [Gameplay patterns](vocabulary/patterns.md) |
| Movement, animation, cameras, weapons or vehicles | [Action and controls](vocabulary/action.md) |
| Enemy behavior, worlds, story, progression or genre rules | [Game systems](vocabulary/systems.md) |
| Interfaces, accessibility, graphics, sound, multiplayer or performance | [Presentation and technology](vocabulary/technology.md) |
| Fog, shadows, materials, texture filtering, rendering artifacts or GPU diagnostics | [Graphics](vocabulary/graphics.md) |
| Rigging, audio mixing, network updates, editor tools, asset imports or debugging | [Production](vocabulary/production.md) |
| Cabinet settings, arcade controls and display timing | [Arcade](vocabulary/arcade.md) |
| Shared-screen play, controller support and display options | [Platforms](vocabulary/platforms.md) |
| Specialist rendering, animation, sound, AI, online services, game programming and writing | [Specialists](vocabulary/specialists.md) |

“Make the headlights glow” can mean three different things. An **emissive material** makes the lamp itself bright. **Bloom** adds a halo. **Volumetric lighting** makes the beam visible in mist. An agent can ask which part should change, then suggest a check that isolates it. Try `python vocabulary.py search "visible flashlight beam" --offline --limit 1`.

From the translator folder, try `python vocabulary.py search "feet on stairs" --offline` for names or `python gamedev.py graph "slow down when I land"` for a worked connection between systems. Both run offline with Python 3.10+. Agents without Python can read the tables directly.

**For maintainers** · [Run recurring research](docs/research.md) and [review a proposed update](docs/proposals.md). New evidence goes into a private draft. Approved additions become searchable the next time an agent asks.

## Explore the knowledge graph

Run these commands in the project folder with Python 3.10 or newer. The graph works offline.

```sh
python gamedev.py graph "slow down when I land" --engine unreal
python gamedev.py graph landing-recovery --to input-buffering
python gamedev.py graph hitstop --depth 2 --engine godot --json
python gamedev.py graph "Stardew"
```

Start with the player's words, a mechanic or a game. A game title gives you its documented mechanics. For a close call, pick the meaning you want and rerun the command with its ID. A match gives you the intended experience, connected mechanics, an implementation idea, tradeoffs, playtests and sources.

For example, a player asks to slow down after a jump. The graph explains why tapping jump again at the right moment can change the result.

```mermaid
flowchart LR
    L[Landing recovery] -->|requires| G[Ground detection]
    L -->|requires| S[Planar speed]
    L -->|requires| D[Deceleration]
    L -->|exception| W[Wall jump]
    L -->|exception| J[Jump buffering]
    J -->|requires| I[Input buffering]
    L -->|visual alternative| A[Animation blending]
    L -->|interacts with| R[Root motion]
```

If the player pressed jump just before contact, a buffered jump can take priority and skip braking. If the player wants a heavier **look** while keeping speed, choose the pose change alone. Only the braking version needs to remove velocity.

| What you need | How to get it |
| --- | --- |
| The name of a mechanic | `search "press jump before I land"` |
| The reasons behind one design | `graph landing-recovery` |
| Engine-specific starting points and documentation | Add `--engine` with `unity`, `unreal`, `godot`, `threejs`, `bevy` or `custom` to a graph query. Check the project version and movement model. |
| A few more connections | Set `--depth` from 1 to 3. Each relationship applies to its own source. |
| A route between two mechanics | Use `--to` with a second term. This finds a shortest directed path across all link types. It ignores depth and engine filters. A path can include alternatives or exceptions. |
| A worked design with tuning and test cases | `plan landing-recovery` |

Prefix each example with `python gamedev.py`. Use `--json` for agent input. For a matched term, look at `root`, `nodes` and `edges`. A game or uncertain description yields `suggestions`. A path query returns `path` and, when applicable, `reverse_path`. The [graph data](data/graph.json) and [contribution guide](CONTRIBUTING.md) describe how to extend this.

**Keep the player's constraints separate.** Search ranks words and cannot reliably interpret “unless” or “don't.” For “only brake on low jumps,” look up landing recovery, then remove braking from both high cases. The agent instructions cover this step. A linked game's observation belongs to the named mechanic only. The proposed code structure and tuning are design suggestions.

## “Slow the player down when they land from a jump.”

A brief **landing recovery** can change three things independently. A knee bend makes a landing look heavy. Braking actually reduces speed. A delay before the next jump changes when the player can act.

> **Agent** — I'd start with a short braking step and keep steering and jumping available. Should a small running hop keep all its speed, or should even that cost a little momentum?
>
> **Player** — Let both slow me down. Use my speed at takeoff. Skip wall jumps.

One possible build uses two braking rates and two jump heights. Speed across the ground selects the rate. Height selects how long it lasts and how quickly the animation blends in. These are suggested tuning values for a prototype.

| Takeoff speed | Rise above takeoff | Braking | Landing pose | Blend in |
| --- | --- | --- | --- | --- |
| Below 5 m/s | Below 1.5 m | 4 m/s² for 80 ms | Soft step | 40 ms |
| At least 5 m/s | Below 1.5 m | 10 m/s² for 80 ms | Running step | 40 ms |
| Below 5 m/s | At least 1.5 m | 4 m/s² for 160 ms | Deep knee bend | 70 ms |
| At least 5 m/s | At least 1.5 m | 10 m/s² for 160 ms | Braced running landing | 70 ms |

For example, land a high jump at 7 m/s after a fast takeoff. With no other forces, 160 ms of braking takes you to **5.4 m/s**. A wall jump should leave you at **7 m/s**. Check the source of the jump before switching to the grounded state. If a legal buffered jump fires on contact, skip recovery entirely.

Check both sides of the cutoff. At 4.99 m/s a high jump ends at 4.35 m/s, while at 5.00 m/s it ends at 3.40 m/s. To avoid that abrupt drop, blend the rate smoothly from 4 to 10 m/s² between 3 and 7 m/s of takeoff speed.

If the player later says “leave small hops alone,” remove braking from the first two rows. Keep the poses, the high jumps and the wall-jump exception.

```sh
python gamedev.py plan "slow down when I land after jumping"
python gamedev.py plan landing-recovery --json
```

The offline command retrieves a worked example. The [chat prompt](PROMPT.md) and [agent skill](skills/gamedev-translator/SKILL.md) explain how to adapt it to the player and project. They also cover requests with no matching plan. The command uses the term's search fields, so a short description works best. It doesn't interpret every constraint or simulate a game.

### Other worked examples

| Player request | Try `python gamedev.py plan` with one of these IDs |
| --- | --- |
| “Let me change direction quickly, but plant a foot at sprint speed.” | [pivot-turn](data/terms/locomotion.json) |
| “Let me slide around corners and boost when I let go.” | [drifting](data/terms/locomotion.json) |
| “Remember a jump even if I let go before I land.” | [jump-buffering](data/terms/movement.json) |
| “Let me dodge out of a swing, and make the last hit feel heavy.” | [animation-cancel, hitstop, slow-motion](data/terms/combat.json) |
| “Keep walls out of the camera. Bring in drums when I'm spotted.” | [camera-collision, adaptive-music](data/terms/camera.json) |
| “Search where I was, ease up after a wave, remember who I helped.” | [last-known-position, adaptive-pacing, dialogue-flags](data/terms/world.json) |
| “Keep some progress after death. Mark a threat for the squad.” | [metaprogression, ping-system](data/terms/progression.json) |

## When you only need the vocabulary

**“I swear I pressed jump. Why did I fall?”**

Two fixes sound almost identical until you put the button press on a timeline.

| What happened | What developers call it | What to change |
| --- | --- | --- |
| You left the ledge → tapped jump → fell | **Coyote time** | Keep the ground jump available for a moment after stepping off. |
| You tapped jump → touched down → stood still | **Jump buffering** | Remember the early press and use it once when you land. |

[Celeste's developer illustrates both](https://maddymakesgames.com/articles/celeste_and_forgiveness/). An agent can now ask **“Did you press just after you left the edge, just before you landed, or both?”** You can answer without knowing either term.

> **You** — Just before landing. Don't change anything about ledges.
>
> **Agent** — Try a 100 ms jump buffer. Remember a fresh tap even if released. On the first valid landing within that window, spend it once and jump. Clear it on expiry, respawn or use. Keep the ledge rules unchanged. A tap 60 ms early should jump once. A tap 150 ms early should do nothing.

The timing above is a starting point for your game.

## Try it

**In a chat**, copy [the prompt](PROMPT.md) and describe a moment in your own words. It works on its own. For graph-backed advice in a file-enabled chat, attach [the graph](data/graph.json), [the games file](data/games.json) and relevant topic files from the list below.

**With a coding agent**, give it access to this checkout and paste this request.

```text
Read skills/gamedev-translator/SKILL.md and use this repo's vocabulary.
My sword hits feel weak. I want the hit to feel heavy without increasing
damage or shaking the camera. Show me what each option would change.
```

The [optional skill](skills/gamedev-translator/SKILL.md) explains how to compare interpretations and turn a choice into a build brief. If your agent loads skills from a separate directory, copy the [skill folder](skills/gamedev-translator) there and tell the agent where the full checkout lives.

**From a terminal**, run these in the repository with Python 3.10 or newer. Local lookup requires no account, network connection or package installation. Use `--offline` with vocabulary search if you configured `GAMEDEV_CODEX`.

```sh
python gamedev.py search "I slide when I let go" --limit 2
python gamedev.py search "Hades"
python gamedev.py search "Stardew"
python gamedev.py search "hit stop" --json
```

Search matches words in names, aliases, player phrases and explanations. A full game title or a listed nickname like “Stardew” returns mechanics linked to that specific game. Check the full title in the result when a series has multiple games. Try a shorter phrase or a related term if it misses. The score is a ranking aid. It cannot decide which mechanic you meant. JSON results include related term IDs, game observations and sources. The default limit is five.

Search for the desired effect on its own. For “heavy hammer hits with no screen shake,” search for `heavy hammer hits` and keep “no screen shake” as a constraint for the agent. The search counts words even when you negate them.

## Browse the database

The [mechanics catalog](data/terms/) contains **7,062 connected mechanics** with implementation ideas, tradeoffs, tests and game examples. **2,659 worked plans** walk through a design choice, implementation steps, boundary cases and interruptions. Try `python gamedev.py plan "grappling hook"` or `python gamedev.py graph "behavior tree"`.

The [game index](data/games.json) holds titles, aliases and general observations. A mechanic can supply a more specific observation for that game. Use its `observations[game_id]` when present, including the locator and review date. [The lookup script](gamedev.py) resolves these automatically. The glossary covers additional titles without a separate game record. Use `python vocabulary.py search "Fallout 4" --offline` to see those examples.

| If you say… | Start here |
| --- | --- |
| “Slow the player down when they land.” | [Landing, animation and turns](data/terms/locomotion.json) |
| “My jump doesn't count.” | [Movement and controls](data/terms/movement.json) |
| “I can't see where I'm going.” | [Camera, aiming and feedback](data/terms/camera.json) |
| “That attack came out of nowhere.” | [Combat and timing](data/terms/combat.json) |
| “I want a reason to save my dodge.” | [Actions, resources and retries](data/terms/actions.json) |
| “I want the town to remember what I did.” | [Worlds, enemies and story](data/terms/world.json) |
| “I want something to carry over when I die.” | [Progression, economies and team communication](data/terms/progression.json) |
| “Keep the map visible but hide enemy movements.” | [Reviewed additions, including fog of war and shroud](data/terms/discoveries.json) |
| “Let me reel up to a ledge and steer around obstacles.” | [Traversal, animation, combat and vehicles](data/terms/design-action.json) |
| “Have the guards change tactics when I block a path.” | [Enemies, levels, progression and systems](data/terms/design-systems.json) |
| “Share the incoming damage between nearby players.” | [Attacks, equipment and party rules](data/terms/design-combat.json) |
| “Make trains wait longer at busy stops.” | [Strategy, logistics, cards and tactics](data/terms/design-strategy.json) |

## Keep it current

Run `python pipeline.py status` for published coverage, private review counts and daily research capacity. The [daily queue](docs/research.md) reserves up to 30 game leads and 45 concepts per day. Over seven days that is 105 times the previous two-game, three-concept weekly ceiling. Source availability and independent review determine how many reach publication. Maintainers can approve an [exact batch](docs/batches.md) or enable [standing approval](docs/batches.md#standing-approval) for independently verified additions. New installations have automatic publication disabled. For a local load test in a source checkout, `python benchmark.py` runs 100 synthetic drafts in temporary storage.

Run `python research.py brief` to see what needs research, including missing examples, gaps people chose to share and a rotating topic. The [maintenance routine](docs/research.md) explains how a scheduled agent researches sources and gets an independent review. Installing this repository alone does not schedule jobs. Searches do not automatically log misses.

CLI and MCP lookups read current local files. After editing the public catalog or baseline, regenerate the offline guide with `python build_guide.py`. For an unmodified Git checkout, run `git pull --ff-only` to receive published changes. Rerun the installer to refresh a game copy. Downloaded copies and chat attachments are snapshots.

```sh
python gamedev.py check
python vocabulary.py check
python build_guide.py --check
python gamedev.py stale --days 180
python evaluate.py --strict
python quality.py --limit 0
python -m unittest discover -s tests
```

`check` validates the data and cross-references offline. `stale` lists entries due for a human review, oldest first. Neither command contacts websites or updates records. See [how to contribute](CONTRIBUTING.md) for the format, review process and search checks.

## License

The project code, documentation and original vocabulary are available under the [MIT License](LICENSE). Include the copyright and permission notice when sharing copies or substantial portions. Linked games, third-party source material, dependencies and separately downloaded models retain their own terms.
