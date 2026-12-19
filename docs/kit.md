# Portable gameplay kit

Find one behavior, inspect its example inputs and export a small source file to try in your game. Run these commands inside the translator folder with Python 3.10 or newer.

```sh
python -m kit find "camera damping"
python -m kit find "jump" --limit 5 --json
python -m kit show camera-damping --engine godot
python -m kit export camera-damping --engine godot --out ../MyGame
```

Export creates the directory if needed and refuses to replace an existing file. Use a scratch directory first if your game automatically imports source. The kit never edits an existing controller or opens your game.

## Bundle source, tests and a guide

Choose one or more distinct rule IDs and one engine. Preview the complete bundle with `--json`, or write it to a **new directory** with `--out`. The two options are mutually exclusive.

```sh
python -m kit bundle coyote-time jump-buffering --engine threejs --json
python -m kit bundle coyote-time jump-buffering --engine threejs --out ../jump-kit
cd ../jump-kit
node check.mjs
```

Expect `Passed 7 cases`. The runner imports the two sibling modules directly. Edit one and rerun the command to check your changes. No translator checkout is needed. Keep this directory outside your game and copy only the `gdt_` source files into it after testing. The CLI validates the whole selection before creating directories and refuses an existing destination, even an empty one. A disk error can leave a partial directory.

Read the generated `README.md` for the target's build command, dependencies, startup example, update timing, ordered inputs, units, expected values and tuning notes. For the jump example, queue a press edge until the next physics tick. Initialize buffered age to -1 and grace remaining to 0. Update the two timers with the tick duration in seconds. When age is nonnegative and grace is positive, accept the jump once, apply the launch velocity and clear both timers. Pass the accepted event to the rules as `consumed` and `jumped` to get those cleared values. Test a press just before landing and another just after leaving a ledge in your controller.

Each target includes a native runner. Use the commands below from its bundle directory. In shells without `&&`, run the executable separately after a successful build. The generated guide includes Windows compiler alternatives.

| Engine | Test command |
| --- | --- |
| custom | `python -E -S -B check.py` |
| threejs | `node check.mjs` |
| godot | `godot --headless --path . --script check.gd` |
| unity | `dotnet run --project check.csproj` (defaults to .NET 8) |
| unreal | `c++ -std=c++17 check.cpp -o check.exe && ./check.exe` |
| bevy | `rustc --edition=2021 check.rs -o check.exe && ./check.exe` |

Python callers can use `kit.bundle.preview(["coyote-time", "jump-buffering"], "threejs")` after importing `kit.bundle`. It returns the same JSON-compatible object as the CLI preview. The `files` mapping contains UTF-8 text keyed by filename. The other fields are `engine`, ordered `rule_ids`, `steps`, `test_command` and `case_count`. Preview uses only the packaged catalog. It never opens your game, fetches data, writes the bundle or runs generated code.

## What counts as an implementation

The library contains **1,031 gameplay rules** in eleven [packs](../kit/packs), each with six language ports. This yields **6,186 exported implementations**. Each rule has one authored expression tree, input names, a result description, tuning advice and numeric examples. A port is a standalone function compiled from that rule for one target language. The dispatcher, examples and integration notes add nothing to the count. The catalog rejects repeated IDs and identical expression trees after replacing variable names with argument and local slots.

| Pack | Rules | Examples | Try |
| --- | ---: | ---: | --- |
| motion | 95 | 299 | `coyote-time`, `continuous-collision-detection`, `camera-rail`, `inverse-kinematics`, `audio-ducking` |
| systems | 107 | 373 | `armor-penetration`, `detection-meter`, `crafting-queue`, `supply-and-demand`, `spawn-budget` |
| survival | 5 | 26 | `scent-trail`, `rain-washout`, `scent-memory`, `lure-selection`, `investigation` |
| vehicles | 104 | 321 | `understeer`, `rumble-strip`, `slipstreaming`, `zipper-merge`, `full-load-order` |
| flight | 104 | 322 | `banked-turn-flight`, `load-factor`, `orbital-decay`, `sail-trim`, `turn-anticipation` |
| production | 102 | 320 | `batch-production`, `alloy-correction`, `rush-production`, `transshipment`, `material-grade` |
| settlement | 103 | 321 | `utility-connection`, `pump-priority`, `overtime`, `refugee-intake`, `crop-disease` |
| rendering | 105 | 355 | `pinhole-projection`, `checkerboard-rendering`, `refraction`, `forward-scattering`, `variance-clipping` |
| sound | 102 | 365 | `amplitude-meter`, `transient-shaper`, `audio-occlusion`, `audio-handles`, `beat-judgment` |
| tactics | 101 | 331 | `four-way-range`, `swap-positions`, `build-order`, `scout-report`, `weighted-voting` |
| tabletop | 103 | 330 | `starting-hand`, `overtrick`, `tile-rotation`, `anagram-count`, `mancala-sowing` |

The functions perform arithmetic, geometric queries and state transitions. Each returns one number. You supply observations and prior state, store the result and connect it to game objects. The kit does not create engine scenes, gather collisions, allocate inventories, run pathfinding for you or prove a game uses these rules. Read the [engine notes](engines.md) for project integration advice.

## Call an exported rule

For `camera-damping`, store the previous camera coordinate as `position`, measure the desired `target` after movement, and supply the frame interval `dt` in seconds. With a half-life of 0.1 seconds, a camera starting at 0 and following a fixed target at 10 reaches 5 in 0.1 seconds and 7.5 after another 0.1 seconds. Use a separate value per axis. A nonpositive half-life snaps to target.

Use the corresponding `--engine` key to export. These examples assume double-precision variables, or regular numbers in JavaScript and Python. Adapt conversions when writing a single-precision transform. The minimum requirements below describe the source file. Your game and build tools may have stricter requirements.

| Target | Requirement and placement | Update in your game |
| --- | --- | --- |
| `unity` | C# 5+ with System.Math. Put the .cs file under Assets. | After the target moves, use `position = gdt_camera_damping.Sample(position, target, 0.1, dt);` in your camera component. |
| `godot` | Godot 4.x. Place the script at the project root or adjust the path. | In the camera node, use `position_x = preload("res://gdt_camera_damping.gd").sample(position_x, target_x, 0.1, dt)`. |
| `unreal` | C++17. Add `#include "gdt_camera_damping.h"` to the calling .cpp in the game module. | In the camera update, use `position = gdt::gdt_camera_damping(position, target, 0.1, dt);`. |
| `threejs` | JavaScript with ES modules. Use `import { gdt_camera_damping } from "./gdt_camera_damping.mjs"`. | Before rendering, use `camera.position.x = gdt_camera_damping(camera.position.x, targetX, 0.1, dt);`. |
| `bevy` | Rust edition 2021 with std. Declare `mod gdt_camera_damping;` beside the exported .rs file. | In the system responsible for camera movement, use `position = gdt_camera_damping::sample(position, target, 0.1, dt);`. |
| `custom` | Python 3.10+. Use `import gdt_camera_damping` from a sibling script. | After simulation, use `position = gdt_camera_damping.sample(position, target, 0.1, dt)`. |

The CLI prints the generated signature, setup, an example call and cases. In `show --json`, each row of `cases` contains the arguments in `inputs` order followed by the expected result. Numeric flags use 0 and 1. Use finite values, nonnegative durations and capacities, whole counts, consistent world units and fractions from 0 through 1 unless an individual rule says otherwise. Time defaults to seconds and angles to radians. Never assume bitwise agreement between math libraries for network lockstep.

For `critical-hit` and `loot-table`, draw a uniform random roll in `[0, 1)`. Zero is valid and 1 is excluded. A roll equal to the critical chance misses. A roll on a loot interval's upper edge goes to the next interval. For `skill-check` and `concentration`, supply actual die results instead.

For `ability-charges`, keep the returned charge count and a separate recharge timer. Add elapsed time to the timer only while below capacity. Pass that total as `elapsed`. To recover the timer state, call the same rule with `requested = 0` to get the count before spending. Clear the timer if that count reaches capacity, even when a cast immediately spends charges. Otherwise subtract the number earned times `recharge_seconds`, clamping any negative roundoff to zero. For example, with a five-second recharge and capacity three, nine seconds from empty yields one charge and four seconds of carry. Nine seconds from two charges fills the last slot and clears the carry. Casting once then leaves two charges and a fresh five-second wait.

## Connect a scent trail to a decision

Run `python -m kit find survival` to see the five rules. Each step runs against state the host owns. Keep scent markers separate from agent memory so rain can erase a trail without instantly erasing an agent's last observation.

1. **Place markers.** Pass distance carried, segment length, marker spacing and teleport status into `scent-trail`. Place the returned number along the walked segment. For ordinary segments, carry the old remainder plus the segment length minus the marker count times spacing. Reset on teleport.
2. **Apply weather.** Feed each marker's previous strength to `rain-washout` with dry and wet loss rates, rain, shelter and elapsed seconds. With initial strength 1, dry loss 0.1, wet loss 0.7 and full rain for one second, exposed strength falls to 0.2 and sheltered strength to 0.9. Retire exhausted markers.
3. **Remember the clue.** Pass nearby observations to `scent-memory` per agent and marker. A detection threshold of 0.25 rejects the exposed marker in the example. Remember the sampled location, update confidence as time passes and keep unseen player positions private.
4. **Choose a goal.** Compare the best reachable trail to food appeal in `lure-selection`. Pass availability 0 for claimed, consumed or unreachable food. Store the selected goal ID for next tick. A positive margin helps prevent rapid switching.
5. **Follow up.** Give `investigation` a goal-change flag and route status. Request a route on action 1, follow on 2 and search on 3. If it returns -1, discard the failed clue before rescoring. The navigation system still chooses a route and reports arrival.

## Check the files

```sh
python -m kit check
python -m kit check --id camera-damping --engine threejs
python -m kit check --pack survival --engine godot
python -m kit check --engine all
python -m unittest discover -s tests -p test_kit.py
python -m unittest discover -s tests -p test_kit_bundle.py
```

The default check runs the Python exports. The all-target command requires the following local tools. It aborts on a missing runtime, build failure, missing result, wrong case ID or numeric mismatch. The runner writes files to temporary directories and uses no external packages.

* For Unity use the Windows .NET Framework 4.x C# compiler or a recent .NET SDK with matching targeting packs.
* For Godot use `godot4` or `godot` on PATH or set `GODOT` to a Godot 4 console executable.
* For Unreal use a C++17 compiler in a Visual Studio Developer PowerShell or a `c++` compiler on PATH. Set `CXX` to the executable path to select one.
* For Three.js use a Node.js runtime supporting .mjs modules.
* For Bevy use `rustc` on PATH or set `RUSTC` to the executable. A working linker for the Rust host target is also required.
* For custom Python the runner uses the interpreter that launched the CLI.

Each language runs the same 3,363 example cases against the files emitted by the exporter, for 20,178 case executions across all targets. For nonzero results the checker allows the smaller of one ten-millionth of the expected magnitude and 0.000001. For zero the absolute tolerance is 1e-10. A one-count discrepancy fails even at a million attempts. Godot runs headless. The remaining checks run in language toolchains outside the game editors. Engine callbacks, actual movement, visual quality, performance and project compatibility require a separate test in your game.

## Add a rule

Use a trusted Python data module in [kit/packs](../kit/packs) and register it in [the pack index](../kit/packs/__init__.py). Use a stable ID, ordered inputs and three or more hand-checked examples producing different results. For example, the following illustrates the shape of a record.

```python
RULES = [
    ("demo", "door-clearance", "width margin radius",
     "usable = max(0, width - 2 * margin); 1 if usable >= 2 * radius else 0",
     "Pass flag for a circular character approaching a doorway.",
     "Increase the margin to leave more space beside the character.",
     [(2, .1, .8, 1), (2, .2, .9, 0), (2, .25, .75, 1)]),
]
```

The expression parser accepts numeric assignments to fresh local names and a final numeric expression. Use `+ - * /`, single comparisons, boolean `and`, `or`, `not`, and `yes if condition else no`. Available calls are `abs`, `floor`, `ceil`, `sqrt`, `sin`, `cos`, `exp`, `log`, two-argument `min`, `max`, `pow` and `atan2`. Guard division and restricted math domains. Validate the pack in all six runtimes, then check the full registry for duplicate IDs or bodies. Pack modules are imported as Python. Only register reviewed project code.
