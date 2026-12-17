<img src="assets/icon.svg" width="56" height="56" alt="">

# Game Dev Translator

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

**In a chat**, copy [the prompt](PROMPT.md) and describe a moment in your own words. It works on its own. To use the curated examples in a file-enabled chat, attach [the games file](data/games.json) and a topic file from the list below.

**With a coding agent**, give it access to this checkout and paste this request.

```text
Read skills/gamedev-translator/SKILL.md and use this repo's vocabulary.
My sword hits feel weak. I want the hit to feel heavy without increasing
damage or shaking the camera. Show me what each option would change.
```

The [optional skill](skills/gamedev-translator/SKILL.md) explains how to compare interpretations and turn a choice into a build brief. If your agent loads skills from a separate directory, copy the [skill folder](skills/gamedev-translator) there and tell the agent where the full checkout lives.

**From a terminal**, run these in the repository with Python 3.10 or newer. No account, network connection or package installation is needed for lookup.

```sh
python gamedev.py search "I slide when I let go" --limit 2
python gamedev.py search "Hades"
python gamedev.py search "Stardew"
python gamedev.py search "hit stop" --json
```

Search matches words in names, aliases, player phrases and explanations. A full game title or a listed nickname like “Stardew” returns mechanics linked to that specific game. Check the full title in the result when a series has multiple games. Try a shorter phrase or a related term if it misses. The score is a ranking aid. It cannot decide which mechanic you meant. JSON results include related term IDs, game observations and sources. The default limit is five.

Search for the desired effect on its own. For “heavy hammer hits with no screen shake,” search for `heavy hammer hits` and keep “no screen shake” as a constraint for the agent. The search counts words even when you negate them.

## Browse the database

The JSON files are the shared vocabulary. A tool can read them directly or call [the lookup script](gamedev.py). Each term includes an implementation idea and a tradeoff. Named game examples have sources in [games.json](data/games.json). Some terms have no linked example yet.

| If you say… | Start here |
| --- | --- |
| “My jump doesn't count.” | [Movement and controls](data/terms/movement.json) |
| “I can't see where I'm going.” | [Camera, aiming and feedback](data/terms/camera.json) |
| “That attack came out of nowhere.” | [Combat and timing](data/terms/combat.json) |
| “I want a reason to save my dodge.” | [Actions, resources and retries](data/terms/actions.json) |
| “I want the town to remember what I did.” | [Worlds, enemies and story](data/terms/world.json) |
| “I want something to carry over when I die.” | [Progression, economies and team communication](data/terms/progression.json) |

## Keep it current

Every lookup reads the current local files. New records work on the next search. For an unmodified Git checkout, run `git pull --ff-only` to receive published changes. Downloaded copies and chat attachments are snapshots.

```sh
python gamedev.py check
python gamedev.py stale --days 180
python -m unittest discover -s tests
```

`check` validates the data and cross-references offline. `stale` lists entries due for a human review, oldest first. Neither command contacts websites or updates records. See [how to contribute](CONTRIBUTING.md) for the format, review process and search checks.
