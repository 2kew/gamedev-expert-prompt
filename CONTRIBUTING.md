# Adding a term or correcting an example

For the [atlas](docs/atlas.md), use exact term names and explain how the two concepts interact. Preserve game editions and distinguish [emulation records](docs/arcade.md) from observed gameplay. Update the [glossary index](vocabulary/README.md) for new tables.

After changing published data or vocabulary, run `python build_guide.py` and include the generated `web/catalog.js` in the same change. Verify with `python build_guide.py --check`. For a new public topic file also update the installer's file list and test a fresh installation.

For a new complete glossary entry, add 9 to 18 distinct lowercase words to `vocabulary/cues.json` under the exact name. Use plain ASCII letters and digits separated by single spaces. Give the cue writer only the term, topic and definition. Choose everyday words that describe what someone would see, do or hear. Keep requests, answers, score reports and previous predictions away from that process. The original blind benchmark stays pinned to its 10,919 request and term pairs. Version any new benchmark explicitly and retain the old results for comparison.

For a technical distinction worth explaining, add a [note](vocabulary/notes.json) keyed by the exact glossary name. Include `aliases`, one or more plain-English `phrases`, a `definition`, a change to `try`, an observable `check`, exact glossary names to `compare` and an HTTPS `url` to primary documentation. Keep example settings and tests separate from claims about a shipped game. When moving a term into the reviewed catalog, migrate useful details and remove its note and any references to its old glossary name.

For a [glossary entry](vocabulary/README.md), keep the six columns in order. Give the term, example request, plain definition, concrete suggestion, observable check and an exact different glossary name for comparison. Verify terminology and have an independent reviewer check the row before publication. Search both layers for near duplicates first, then run `python vocabulary.py check` and try the example with `python vocabulary.py search "short phrase"`. Avoid game claims, code, extra table separators and Markdown formatting inside cells. Use the process below for a full catalog entry. When a term gains a full mechanics record, keep the glossary comparisons intact. Lookup keeps entries with game evidence available even after promotion. Follow [game evidence review](docs/evidence.md) to document additional games, sources or uses for the same term.

For recurring research, follow the [maintenance routine](docs/research.md) and [proposal format](docs/proposals.md). Keep drafts and review records under `.local/proposals/`. Manual approval is the default. Only an opted-in source checkout can use [standing approval](docs/batches.md#standing-approval) for reviewed batches. Direct edits below are for maintainers working on the live files, including corrections that require replacing existing content.

Start with a real sentence that was hard to express. Remove any personal or project details. Search for the sentence, a likely term and a familiar game before adding anything.

- **The concept exists.** Add the wording to `phrases` or an established synonym to `aliases`. “I pressed too early” is player wording. “Jump buffer” is an alias.
- **The rule is different.** Add a record in the closest topic under [data/terms](data/terms). For a new topic, add a UTF-8 JSON file containing an array of records. The lookup discovers it automatically. Add the topic to the README.
- **A game illustrates it.** Check the source, add or update the game in [games.json](data/games.json) and reference its ID in the term. Leave `examples` empty when the connection is uncertain.

## Record format

Copy a nearby record such as the first entry in [movement.json](data/terms/movement.json). All fields below are required.

| Field | Meaning |
| --- | --- |
| `id` | Unique stable identifier in lowercase letters, digits and single hyphens. Preserve it when improving the display name. |
| `term` | Display name. Indicate in the definition when usage varies or the name is descriptive shorthand. |
| `aliases` | Array of alternate names or spellings, possibly empty. |
| `phrases` | Nonempty array of things a player might say. Include the event or timing that distinguishes nearby ideas. |
| `definition` | Plain explanation of what happens. |
| `implementation` | One plausible way to build it. Describe the trigger, rule and reset where applicable. |
| `tradeoff` | A concrete downside or failure case worth testing. |
| `related` | Array of other term IDs to compare or combine, possibly empty. |
| `examples` | Array of game IDs, possibly empty. |
| `reviewed` | Date of the last content review in YYYY-MM-DD format. |

The games file is an object keyed by stable game ID. Each game has four required strings, `title`, `observation`, `url` and `reviewed`. Add an optional `aliases` array for names people actually use, such as `["Stardew"]` for Stardew Valley. Link each game to at least one term.

Keep names, IDs and aliases distinct across games and across terms. Search ignores case, spacing and punctuation. A single record can include spelling variants. Put ambiguous descriptions in `phrases`.

Use a specific HTTPS source such as a developer explanation, manual or official gameplay description. Record only the behavior the source supports. Include the version in the observation if relevant. Keep suggested implementation details and tuning in the term or build brief. When a source changes, check every term that references that game.

## Connect a mechanic

In [graph.json](data/graph.json), key a node by the existing term ID. The vocabulary file owns the definition, phrases, implementation, tradeoff and game links. The graph adds a one-sentence player goal in `intent`, a list of `links`, shared `techniques` IDs and at least one observable check in `tests`. Write each link in the direction a designer would ask the question.

```json
{
  "type": "exception",
  "target": "jump-buffering",
  "why": "A legal jump queued before touchdown takes priority over ordinary landing recovery."
}
```

| Type | Use it when |
| --- | --- |
| `requires` | The selected implementation depends on this capability. State any conditions in the reason. Keep prerequisites acyclic. |
| `alternative` | The player can choose another approach. Explain which result changes. |
| `exception` | Another state or event can bypass, interrupt or override a rule. Say which wins. |
| `interacts` | The systems share timing, state or an effect and must agree when combined. |

Add a reverse edge only if its direction has its own useful explanation. A neutral `related` ID in a term file does not create an edge. When a game illustrates a neighbor, keep its example on that neighbor. Never transfer a claim about a mechanic just because a path exists.

Reuse a technique when the engine integration is shared. A technique has a `title` and an `engines` object with `unity`, `unreal`, `godot`, `threejs`, `bevy` and `custom` entries. Each needs practical `advice` and a supporting HTTPS documentation `url`. Keep assumptions about components explicit. Prefer a missing technique to an invented engine feature.

Test `python gamedev.py graph "player phrase" --json`, an exception and a path in both directions. Check an ambiguous phrase too. Run the checks below, open any new sources and update the graph's top-level `reviewed` date after reviewing the graph. The graph has one review date independent of term and game dates. Incomplete catalogs can still use search and plans. The published database should cover every term.

## Add a worked plan

For a behavior that spans several systems, add an optional `plan` object to its primary term. See [landing recovery](data/terms/locomotion.json) for a movement example and [dialogue flags](data/terms/world.json) for a story example. Keep the player's search wording in the term's `phrases`. The plan body is for reading after a match. Put component IDs in `related` and review the plan with its parent term.

| Plan field | Content |
| --- | --- |
| `question` | One player-facing question that changes the implementation. |
| `options` | At least two strings describing different outcomes and costs. |
| `steps` | One or more strings describing how to build one option in order. Name the option, assumptions, responsible systems, timing and handoffs. |
| `cases` | At least two objects with nonempty `when` and `then` strings. Cover meaningful combinations and define which side owns a threshold. |
| `interrupts` | One or more strings covering exclusions, priority, cancellation or cleanup. |
| `tests` | At least two strings with observable outcomes. Include a nearby case where the effect must stay off. |

Use arrays for all fields except `question`. Treat example numbers as starting points. Keep game observations distinct from proposed implementation choices.

Run `python gamedev.py plan "player wording" --json` and check the first result's `plan` and `components`. For a word match, `suggestions` lists other plausible terms. An exact term lookup skips alternatives. A miss has an empty `results` array and a `suggestions` array. Try a similar request that should select a different term. For instance, landing a jump, pressing jump before landing and landing a hit are different events.

## Check the change

1. Run `python gamedev.py check` and `python -m unittest discover -s tests`. Resolve malformed data, duplicate IDs or names and unknown references before sharing.
2. Try `python gamedev.py search "your phrase" --limit 3`, then a paraphrase absent from the database. Try a close alternative too. For example, early and late jumps should favor different fixes.
3. Open any changed source and compare the actual behavior with the claim. The offline validator checks URL structure only. Include the queries, expected results and evidence with the proposed change.

Run `python gamedev.py stale` for entries last reviewed at least 180 days ago, or set another interval with `--days`. Check whether terms still describe the behavior accurately and whether examples and links still hold. Correct or remove unsupported claims. Advance a review date only after checking that record. A new release or reported mistake can warrant an earlier review.
