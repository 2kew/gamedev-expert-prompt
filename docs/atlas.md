# Design atlas

Use the atlas to compare two ways to build a feature or trace how decisions interact. It runs offline with Python 3.10+.

```sh
python atlas.py show "god rays"
python atlas.py show "Hard landing"
python atlas.py show "Behavior tree"
python atlas.py show "Audio occlusion"
python atlas.py path "Impact speed" "Landing recovery"
python atlas.py path "Behavior tree" "Spatial audio"
python atlas.py check
```

Commands print JSON. Use an exact term, a mechanic ID or an unambiguous mechanic or technical-note alias. For a natural-language request, first find the term with `python answer.py "sunlight streaming through trees"`. Unknown names and unreachable paths return `null` with exit code 1. A path from a known term to itself is `[]`.

## Read a plan

Start with the question and choose an outcome. Run the setup and steps, adjust one control at a time and compare the tests with the same inputs. The fixed conditions describe what to hold steady. Treat numbers as starting points. Any game observation belongs to its named example and source. Proposed changes, tuning and expected results are design suggestions.

* **Heavy landing.** Compare a knee bend with an action lock. Keep the launch and platform movement identical. Check horizontal speed and the first legal action separately. Follow **Impact speed** for a moving lift and **Landing recovery** for a worked four-case braking example.
* **Light shafts.** Frame one gap in the forest canopy. Compare a screen effect with a shadowed volume as the sun leaves view. Block the gap and time the residual streak. A bright halo alone is a reason to look at **Bloom**.
* **Behavior tree.** Give a guard two cover slots, then block both. Check that a reload still starts and canceled requests leave no reservation. Follow **Utility AI** to compare ranked choices with a fixed branch order.
* **Audio occlusion.** Close a door without moving the listener. Compare direct gain alone with gain plus filtering at matched loudness. Check the room return and an unrelated warning independently.

The original data has 1,198 glossary entries in 80 topics and 99 mechanics. Twelve glossary entries have dedicated experiments. Another 574 combine individually authored A/B pairs with the term-specific implementation, check and reset procedure. The remaining 612 combine an unchanged baseline with the term's suggested intervention and fixed starting conditions. The counts in `check` distinguish unique authored option pairs from distinct combinations of steps and tests. Matching text alone cannot establish whether a trial works in a particular project.

The expanded atlas includes 10,919 glossary terms. A term with a gameplay record shares one node across both catalogs. Its `plan` describes the mechanic and its `trial` keeps the glossary experiment. For example, the **Behavior tree** trial probes cover reservations, while its worked plan compares when to recheck priority. Run `python gamedev.py plan behavior-tree` to inspect both the proposed behavior and its boundary tests.

The 4,212 specialist, 18 arcade and 13 platform entries each include a suggested change, a check and a named comparison. Follow links to find other systems to test. A link describes a possible interaction in your design and makes no claim about how a cited game is implemented.

## Python interface

```python
import atlas
import gamedev
import vocabulary

terms, games = gamedev.load(gamedev.DATA_DIR)
graph = gamedev.load_graph(gamedev.DATA_DIR, terms)
index = atlas.build(vocabulary.load(), terms, graph, games=games)
entry = index.describe("god rays")
steps = entry["plan"]["steps"]
route = index.path("Ground normal", "Impact speed")
counts = index.stats()
```

`index.terms` lists canonical names. `describe` returns a JSON-compatible dictionary or `None`. Each entry contains its name in `term`, a list of `links` and a `plan` with `kind`, `steps`, `tests` and `pitfalls`. Glossary records retain their original fields including `note` and `examples` when available. Mechanic records keep `id`, `game_ids` and graph technique IDs. The CLI and MCP pass `games` to fill `examples` from the mechanic when a glossary example is unavailable. For all of a mechanic's game-specific observations, use `gamedev.py graph` with the mechanic ID. When reading raw records, overlay the term’s `observations[game_id]` on the corresponding `games` entry when present. A path never transfers an observation to a different term.

| Plan kind | Available guidance |
| --- | --- |
| `experiment` | Handwritten setup, competing approaches, sequence, controls, failure case and test, plus the original checks |
| `detailed` | Term-specific A/B pair, implementation and checks with a repeat of trial A to catch state left over from B |
| `topic` | Baseline versus the glossary proposal with the same fixed starting conditions |
| `worked` | Existing mechanic plan with its cases, interruptions and additional graph tests |
| `mechanic` | Catalog implementation, tradeoff and available graph tests |
| `fallback` | Available glossary steps and tests, a question and a list of missing inputs |

`path` uses breadth-first search and returns a shortest list of edges or `None`. Each edge carries `source`, `target`, `type`, `why`, `origin` and `reverse`. An interaction identifies shared timing, state or output. An alternative offers a design choice. An exception can override a rule. Only `requires` describes a prerequisite for the stated implementation. In the opposite direction the type becomes `required_by`. Other reverse labels include `exception_to` and `compared_by`. Reversed interactions and alternatives retain the original explanation. A route can cross several designs and is unsuitable as a build order.

Explicit mechanic links take precedence over atlas links for the same pair. A more specific relation also takes precedence over a neutral comparison. Otherwise `related` and note comparisons link to the other definition or available request. The graph does not infer requirements from topic membership or a shared game.

## Extend or check the rules

Edit [the rule data](../research/atlas.json) by exact topic or display name. Register a topic under `profiles` to opt into baseline trials. The profile text is editorial context and generic trials use neutral controls. Add two distinct alternatives under `variants`, or an independent worked trial under `experiments`. Choose either a variant pair or an experiment for a term. New links take a source, type, target and reason. State conditions for any prerequisite. List reverse directions separately only when they offer different advice.

Missing graph data, new topics and request-only rows are supported. New complete terms in a known topic use its baseline trial. Unknown topics keep their supplied steps and tests. Missing named rule endpoints are skipped in partial catalogs and reported in `index.omitted`. The CLI check exits 1 for missing rule names, malformed rules or prerequisite cycles. Inspect fallback counts and isolated entries before publishing. Regenerate the field guide when its inputs change.

```sh
python atlas.py check
python -m unittest discover -s tests -p test_atlas.py
python build_guide.py
python build_guide.py --check
```
