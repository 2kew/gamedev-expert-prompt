# Game development vocabulary

All **10,919 terms across 688 topics** include an everyday request, a definition, an implementation idea, a concrete test and a comparison. Each has at least one [game example](evidence/) with a source and locator. Separate Codex reviewers checked the entries and evidence. Try the proposed steps and tests in your own project. The [evidence guide](../docs/evidence.md) explains which claims the sources support.

Browse by subject, search from the translator folder or call the MCP `vocabulary` tool.

| Table | Topics | Terms | What you can look up |
| --- | ---: | ---: | --- |
| [Action](action.md) | 20 | 322 | Movement, collisions, landing, rigging, animation, controls, camera, fighting, shooting and vehicles |
| [Systems](systems.md) | 22 | 349 | Enemies, stealth, levels, procedural worlds, story, quests, progression, economy, survival, strategy, simulation, puzzles, cards and rhythm |
| [Technology](technology.md) | 20 | 325 | Interfaces, accessibility, rendering, art, lighting, effects, audio, multiplayer, networking, performance, saves, tools, testing and localization |
| [Graphics](graphics.md) | 10 | 120 | Fog, light, shadows, reflections, materials, textures, post-processing, artifacts, particles and GPU diagnostics |
| [Production](production.md) | 8 | 82 | Animation authoring, rigs, sound, music, networking, editor workflows, content builds and runtime debugging |
| [Arcade](arcade.md) | 1 | 18 | Emulated inputs, display timing, audio and cabinet settings |
| [Platforms](platforms.md) | 2 | 13 | Co-op formats, control and display options with [store feature evidence](../docs/storefront.md) |
| [Gameplay patterns](patterns.md) | 390 | 5,478 | Two publisher examples per rule across traversal, combat, strategy, simulation, storytelling, puzzles, sports and cooperative play |
| [Specialists](specialists.md) | 215 | 4,212 | Rendering, motion, audio, art, AI, interfaces, combat, strategy, programming, multiplayer and narrative |

For a local lookup include `--offline`. Otherwise `GAMEDEV_CODEX`, when configured, can forward the query to Codex. For no-network requests use the local files or these commands.

```sh
python vocabulary.py search "two enemies attack at once" --offline --limit 3
python vocabulary.py search "rubber banding" --offline --json
python vocabulary.py search "landing blend" --offline
python vocabulary.py search "god rays" --offline --limit 1
python vocabulary.py search "cut the low rumble from dialogue" --offline --json
python vocabulary.py check
```

## How to read a result

A request illustrates **one possible meaning**. These are leads for a conversation. Terms vary across games, studios and engines. Check the reviewed catalog first with `python gamedev.py search "coyote time"`. Glossary search keeps independently sourced examples visible when a term also has a mechanics entry and may suggest unrelated rows that share a word like “time.” It cannot reliably interpret exceptions or distinguish an unwanted effect from a request to add it. Try a shorter phrase and check the proposed behavior.

For example, **rubber-banding** could mean trailing racers getting a speed boost or an online player snapping back after a correction. Ask which moment the player saw. A racing designer might tune the catch-up rule. A network programmer might inspect the difference between the local and server positions.

## Compare technical options

For visual effects, sound and developer workflows, start with these tables. Selected terms have [technical notes](notes.json). Each note includes alternate search phrases, a definition, a change to try, a check, nearby terms and an engine reference. The change and check are suggestions to adapt to your project.

For example, search **reflections disappear at screen edges**. The note for **Screen space reflections** suggests keeping a puddle in view while turning away from the reflected building. Compare **Planar reflection** if reflections must include objects outside the camera view. Check the extra rendering cost on the target hardware.

## Combine a glossary term with a reviewed mechanic

> I want a heavy landing when I come down fast. Keep the speed I was running at, skip wall jumps, and let me jump again immediately.

1. Find [landing recovery](../data/terms/locomotion.json) with `python gamedev.py graph landing-recovery`. Keep steering and speed intact. Use the pose-only option.
2. Look up [impact speed](action.md#landing-measurements-and-movement-rules) and [blend duration](action.md#animation-transitions-and-state-changes). A possible rule is to sample the downward speed relative to the floor just before contact and blend into a deeper knee bend on harder impacts. Leave horizontal velocity alone.
3. Check the previous jump state before the grounded transition. Skip wall jumps and let a valid queued jump take priority. Compare two landings with the same running speed and different fall speeds. The pose should differ, and both should preserve speed. A jump on contact should play immediately.

The second and third steps are design suggestions for this request. Cite only the specific observations in the term's `examples` array. See [how evidence is reviewed](../docs/evidence.md). Use the [reviewed catalog](../README.md#browse-the-database) for richer entries, the [agent setup](../docs/agent-access.md) to use both layers in a game, and the [contribution guide](../CONTRIBUTING.md) to add or promote terms.
