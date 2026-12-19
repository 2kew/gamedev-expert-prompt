# From a request to a build brief

Use Python 3.10 or newer from the translator folder. The output is Markdown by default. Add `--json` for an agent.

```sh
python compose.py "slow down when I land unless I was running fast or jumped high"
python compose.py "coyote time and jump buffering" --engine godot
python compose.py "heavy hammer hits" --with knockback --exclude camera-shake
python compose.py "land heavily without losing speed" --project "../My Game" --json
```

After [installation](install.md), run `python tools/game-dev-translator/compose.py "landing-recovery" --project .` from the game root. Choose a trusted checkout. The [local scan](project.md) contributes engine hints and relative file locations. Check active controllers, clips and existing timers at those lines before making changes. The scanner cannot tell which code runs in a particular scene. Review filenames and your goal before sharing the brief.

## Read the result

- **proposal** gives a possible build order. Only required links bring in prerequisites. Shared dependencies appear once. Compare each exception, alternative and integration check against your actual game.
- **clarify** means a decision remains. “Slow down when I land a hit” could mean freezing the fighters or slowing the world. Choose `hitstop` or `slow-motion` and rerun with the ID.
- **conflict** means a rule needs something you excluded, or you explicitly included and excluded the same mechanic. Resolve it before building.

Use repeatable `--with ID` and `--exclude ID` for precise additions or exclusions. Use `--engine` with `unity`, `unreal`, `godot`, `threejs`, `bevy` or `custom` when working without a game folder. A mismatch with a detected engine stops the command. The read-only MCP tool `compose` takes `query`, optional lists of reviewed IDs in `include` and `exclude`, and optional `engine`. Project paths stay on the CLI.

## Test the landing rule

The first example chooses the **slow, low** case only. Fast starts at 5 m/s horizontal speed relative to the support at takeoff. High starts at 1.5 m of rise from takeoff. At exactly either threshold this request preserves speed. The four proposed test cases use contact speeds of 3 and 7 m/s. A slow, low jump drops from 3 to 2.68 m/s. The other three lose nothing to landing recovery.

The working assumption is an ordinary jump. A wall launch cancels eligibility even if the character returns to a generic falling state. An already legal buffered jump wins on contact. Keep visual weight separate from speed loss and let only one system move the character. Compare `land heavily without losing speed` (pose only) with `keep my speed when I land from a wall jump` (leave ordinary landings unchanged).

This is a rules-based starting point. It recognizes some common landing exceptions, timing ambiguities and named exclusions. It can misread compound sentences, negative wording, project-specific states and numerical requirements. Always compare the returned `query`, `selected`, `excluded`, `questions`, `conflicts` and `cases` with the original request. For a complex goal, compose the main event first, add mechanics by ID and carry other constraints into the brief explicitly. Only landing recovery has a calculated case table. Use `python gamedev.py plan ID` to read a stock example independently.
