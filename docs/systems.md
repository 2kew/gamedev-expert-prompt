# Design a game system

Describe several actions together and keep any exceptions in the request. Run from the translator folder with Python 3.10 or newer.

```sh
python systems.py "Enemies track my scent, rain washes it away and I can distract them with food."
python systems.py "Let designers edit branching dialogue that unlocks quests with loot." --json
python systems.py "Show god rays in mist at 60 FPS"
```

The first command prints a Markdown handoff. Add `--json` for event contracts, dependency IDs, checks by phase and source references. Both modes use the local catalog. They require no project, model download or network connection.

## Test shared resources and exclusions

Try `python systems.py "Sprinting or dodge rolls using stamina, but no cooldown." --json`. Stamina supplies both alternatives. The planner asks which to prototype first. A rejected cooldown should be absent. With a connected agent, `answer` can include an engine and `bundle: true`. Check for a resolved proposal before using the returned files. A bundle implements only the rules named in `rule_ids`. Follow the [agent guide](online.md) to check integration in the game.

## Follow a clue through the system

For the scent example, first test the weather simulation and the food lure in isolation. Drop one piece of food between two agents. Both should detect the item and at most one should consume it. Under the same storm, compare rain exposure under a roof and beside it.

| Phase | Component | Observable effect |
| --- | --- | --- |
| 1 | Weather and food | Rain varies with shelter. A settled piece of bait emits one active attraction source. |
| 2 | Scent field | Each marker loses strength with time. Exposed markers disappear first in rain. |
| 3 | Perception and sensory memory | The agent retains its last detected point as the hidden player moves away. Food and trail clues have separate identities. |
| 4 | Utility AI | A strong lure can interrupt pursuit. A small change near a tie keeps the current goal. |
| 5 | Navigation and investigation | The agent moves toward the chosen point, reports blocked routes and stops searching exhausted clues. |

Repeat with “rain must not erase my scent.” Compare matching covered and exposed trails. The proposed rule now keeps both on the same decay schedule. Try “without rain or food distractions” to remove those components and their connections.

## Read the handoff

* `status` is `proposal`, `clarify` or `unknown`. Check `conflicts`, `questions`, `exceptions`, `exclusions` and `unknowns` before implementing a proposal. The original `query` is preserved verbatim.
* Each entry in `mechanisms` names an owner, trigger, inputs, state, outputs, rule, alternative, tradeoff, edge case and observable test. The `reason` records a matching clause or why a dependency was inferred.
* `interactions` connect producers to consumers with an event, rule and test. Contracts and graph prerequisites determine `requires` and the build `phases`. A catalog `interacts` link offers a comparison without forcing a build order. Independent components may share a phase.
* `sources` identify related glossary rows, reviewed mechanic IDs and, where available, located game observations. An observation supports only the recorded behavior or claim at that location. System contracts, ordering, tuning and tests are design suggestions. The tool does not run a game or claim that a cited title uses this architecture.

## Reuse a catalog

```python
import gamedev
import systems
import vocabulary

terms, games = gamedev.load(gamedev.DATA_DIR)
graph = gamedev.load_graph(gamedev.DATA_DIR, terms)
designer = systems.SystemDesigner(vocabulary.load(), terms, graph, games)
for query in ("Rain waters crops and harvests fill inventory",
              "Turn based deckbuilding where waves of enemies drop cards"):
    result = designer.design(query)
    print(systems.markdown(result))
```

Use `systems.design(query, rows, terms, graph, games)` for one request. Reuse a `SystemDesigner` for a batch and rebuild it when the catalog changes. Each call creates a fresh result. Run `python -m unittest discover -s tests -p test_systems.py` for focused checks.

## Coverage and limits

The composer combines authored mechanisms for AI senses, weather, supplies, production, farming, trade, generated levels, gates, encounters, decks, turns, quests, dialogue, rendering, profiling, sound, rhythm, accessible cues, multiplayer movement, saves and content authoring. Exact catalog names, aliases and example requests can add other mechanisms and their graph prerequisites. A mechanism marked `specialized: false` uses a catalog change and check with a generic trial description. The overall `specialized` flag means at least one authored component matched. `compound` counts inferred dependencies as well as explicit matches.

Matching uses English cues and clause boundaries. Long or ambiguous sentences can hide conditions inside a recognized clause. A missing interaction means the tool has no rule connecting those parts. Keep the original goal with the handoff, especially for numerical limits, priorities and exceptions. Ask for one observable trigger and outcome for each unresolved clause.
