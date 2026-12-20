# Technique recipes

Use a recipe when a player goal needs several mechanics working together. Each proposal gives the components a job, specifies how they interact and suggests decisions, an alternative, risks, tuning and observable checks. Use the [systems guide](systems.md) for a more detailed handoff.

For example, a player can miss a jump by pressing too early or too late. **Coyote time** gives a late press a chance after leaving a ledge. **Jump buffering** preserves an early press until touchdown. If both systems act on the same press, a player can get two jumps. The platforming recipe consumes both permissions on takeoff. Try a press just before landing and count takeoffs, then walk off an edge and test the last allowed tick and the tick after.

## Browse or select

Run from the repository root with Python 3.10 or newer. The functions use the loaded catalog and work offline.

```python
import gamedev
import recipes
import vocabulary

terms, games = gamedev.load(gamedev.DATA_DIR)
rows = vocabulary.load()  # Or use an existing GlossaryIndex.rows
catalog = rows, terms, games
by_id = {item["id"]: item for item in recipes.all_recipes(*catalog)}
print(by_id["forgiving-platforming"]["interactions"])

goal = "Guards should look for me without knowing where I went"
for item in recipes.recommend(goal, *catalog, limit=1):
    print(item["title"], item["decisions"], item["tests"])
    for part in item["components"]:
        print(part["term"], part["role"])
        for example in part["examples"]:
            print(example["game"], example["observation"], example["url"], example["locator"])
```

| ID | A decision to try |
| --- | --- |
| `forgiving-platforming` | Does releasing a queued press produce a short hop? |
| `weighty-melee` | Can one swing pause the attacker twice if it hits two enemies? |
| `searching-enemies` | Which clue gives the guard permission to update the search destination? |
| `cinematic-interiors` | How dark can the exit get as a window enters the frame? |
| `satisfying-loot` | Which drops reset the streak of misses? |
| `living-settlements` | Can a shop open if the vendor is delayed? |
| `dodge-roll` | Does hitting a wall end protection immediately? |
| `camera-feel` | When should the framing respond to a direction change? |
| `balanced-economy` | How many sessions should a first upgrade cost after upkeep? |
| `clear-dialogue` | What happens to music when one of two speakers stops? |
| `short-retries` | Which shortcuts stay open after death? |
| `remembered-choices` | When does a conversation commit a promise? |

`recommend` accepts an ID, a title or natural wording. It returns up to three matching proposals in catalog order by default. The matcher looks for related clues in the same clause. “AAA lighting in my kitchen” matches cinematic interiors. In “Combat should be fast. Add satisfying loot.” the word “satisfying” describes only the loot.

A recognized veto drops the affected recipe as a unit. “Dodge roll with stamina disabled, but add satisfying loot” keeps the loot proposal. A zero stamina cost also rules out the roll because the proposal charges stamina on acceptance. A choice between goals, a reference question or a miss can return an empty list. Use explicit IDs from `all_recipes` for deterministic browsing. Check unusual phrasing and constraints before adopting any proposal.

## Evidence and scope

Each `kind="proposal"` record contains `id`, `title`, `components` and lists of strings in `interactions`, `decisions`, `alternatives`, `risks`, `tuning` and `tests`. The alternative is a separate design option. Treat its tradeoff independently of the proposed rules.

Each component has an exact catalog `term`, its proposed `role`, an optional reviewed mechanic `id` and an `examples` list. Up to two components per recipe include a direct observation with `game`, `observation`, `url`, `locator`, `kind` and `reviewed`. An example supports only its own component and the specific claim at that location. The interactions and tuning are original proposals. An empty example list can reflect the citation limit or the absence of a scoped observation. Shared game descriptions and neighboring terms never supply evidence. A partial catalog omits recipes missing any component or all direct observations.

Run `python -B -m unittest discover -s tests -p test_recipes.py` to check the recommendations and source associations against the local catalog.
