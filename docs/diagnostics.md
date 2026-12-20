# Measure an attack and compare two captures

Use this offline tool with telemetry exported from your own project. It reads JSON, prints a report and exits. It never opens an editor, runs the project, writes a report file or sends telemetry. Python 3.10+ is sufficient.

## Try a synthetic pair

Save this as `baseline.json` in your working directory.

```json
{
  "scenario": "practice-room/jab",
  "fps": 60,
  "trials": [
    {"id": "front-1", "input_ms": 0, "start_ms": 20, "hitbox_on_ms": 60,
     "contact_ms": 64, "hitbox_off_ms": 76, "hitstop_start_ms": 64,
     "hitstop_end_ms": 94, "feedback_ms": 70, "reaction_ms": 98,
     "frames_ms": [16, 16, 17, 16]},
    {"id": "front-2", "input_ms": 100, "start_ms": 118}
  ]
}
```

Save this as `variant.json`.

```json
{
  "scenario": "practice-room/jab",
  "fps": 60,
  "trials": [
    {"id": "front-2", "input_ms": 0, "missed": true},
    {"id": "front-1", "input_ms": 100, "start_ms": 110, "hitbox_on_ms": 150,
     "contact_ms": 154, "hitbox_off_ms": 166, "hitstop_start_ms": 154,
     "hitstop_end_ms": 184, "feedback_ms": 160, "reaction_ms": 188,
     "frames_ms": [16, 16, 19, 23]}
  ]
}
```

Run from the directory containing `diagnostics.py`.

```sh
python diagnostics.py baseline.json
python diagnostics.py baseline.json variant.json
python diagnostics.py baseline.json variant.json --fps 60 --json
```

The first attempt started 10 ms earlier relative to its button press in the variant. Startup stayed at 40 ms. The other press was missed in the variant, so there is **only one paired start measurement**. The missed rate rose by 50 percentage points across the two known outcomes. In the one matched frame window, two of four intervals exceeded budget in the variant versus one in the baseline. Repeat the test before making a tuning decision.

## Capture format

Use one UTF-8 JSON object per regular local file, up to 4 MiB. Choose a trusted directory that stays unchanged during the read. The loader rejects UNC paths, symbolic links and Windows reparse points, including junctions, anywhere in the path. It assumes drive letters and mounted directories refer to local storage. It cannot detect a mapped network drive or a remote filesystem mounted as a local directory.

Omit unavailable fields. Unknown fields, duplicate JSON keys, nulls, nonfinite numbers and numeric strings are invalid. The loader also rejects nonzero JSON numbers that would round to zero when decoded as floats.

| Trace field | Meaning |
| --- | --- |
| `trials` | Required array of 1 to 10,000 objects. Use one row per attack attempt, including missed presses, or per independent frame window. |
| `scenario` | Optional label for the controlled setup. Use the same label for both captures. |
| `fps` | Optional positive target frames per second. The frame budget is 1000 / fps ms. Without a target, budget statistics are null. `--fps` overrides the target for both files. |

Use one monotonic, unscaled clock in milliseconds within a row. The origin can change between trials. Timestamps are nonnegative. Numbers are bounded by 2^53 and the frame budget must be finite. IDs and scenario labels are printable strings of 1 to 128 characters without surrounding whitespace.

The analyzer uses decimal strings of the decoded numbers for timestamp differences, even-sample medians and paired deltas. For example, 0.1 to 0.3 ms and 100.1 to 100.3 ms both yield 0.2 ms. Use a clock origin near the trial to preserve fine timing. The analyzer cannot recover digits already lost when recording or decoding a large timestamp.

| Trial field | Meaning |
| --- | --- |
| `id` | Required, unique within the capture. Reuse across runs for the same planned attempt or frame window. |
| `input_ms` | Button edge first registered by the application. |
| `start_ms` | First transition into attack execution. |
| `hitbox_on_ms`, `hitbox_off_ms` | Opening and closing of the first relevant damage window. |
| `contact_ms` | First confirmed hit within that window. Omit for a whiff. |
| `hitstop_start_ms`, `hitstop_end_ms` | Actual freeze start and release. Record equal times only for a verified zero duration. |
| `feedback_ms` | First measured hit cue. Use the same channel and callback in both runs. |
| `reaction_ms` | First measured target reaction. It may occur during or after hitstop. |
| `missed` | Optional boolean, requires `input_ms`. True means a verified unconsumed press after its eligible window closed. True excludes all other attack timestamps. False confirms consumption even if start timing is unavailable. A recorded start also confirms consumption. |
| `frames_ms` | Optional array of positive consecutive frame **durations**, up to 250,000 samples across the trace. Avoid overlapping windows or counting a frame twice. |

Each row needs a timestamp or a frame duration. For an attack the known times must follow input → start → hitbox open → contact → hitbox close. Hitstop, feedback and reaction are each on or after contact, independently of hitbox close. Hitstop ends on or after it starts. Equal times are allowed. These checks span missing intermediate events. An ordering error excludes the attack from all timing and input counts and retains the frame data. The first three errors include zero-based row indices. Other schema errors reject the trace. CLI errors go to stderr with a nonzero exit status.

## Wire in a recorder

Here is a Python example for a single controlled attempt. Connect the functions to the corresponding callbacks in a development build. Keep a separate row per in-flight attack and carry its ID through collision, feedback and reaction callbacks.

```python
import json
import time

origin = time.perf_counter_ns()
row = {"id": "front-1", "frames_ms": []}
trace = {"fps": 60, "scenario": "practice-room/jab", "trials": [row]}

def mark(event):
    # Preserve the first occurrence if a hit overlaps several simulation ticks.
    row.setdefault(event, (time.perf_counter_ns() - origin) / 1_000_000)

def on_frame(elapsed_unscaled_seconds):
    row["frames_ms"].append(elapsed_unscaled_seconds * 1000)

def on_button_pressed():
    mark("input_ms")

def on_attack_entered():
    mark("start_ms")

def on_buffer_expired_unconsumed():
    row["missed"] = True

# At damage activation call mark("hitbox_on_ms"), at confirmed hit call
# mark("contact_ms"), and so on. Export after the observation window closes.
def export_capture(path):
    with open(path, "x", encoding="utf-8") as stream:
        json.dump(trace, stream, allow_nan=False)
```

Use unscaled intervals between frame callbacks, especially while the simulation is frozen. A callback records when game code ran. Display scanout, speaker output and physical switch latency require separate instrumentation. Match the cue you care about and avoid treating an effect request as proof that pixels changed.

## Read the report

`diagnostics.load(path)` reads and decodes bounded JSON only. Call `diagnostics.analyze(trace, fps=None)` or `diagnostics.compare(baseline, variant, fps=None)` to validate the decoded objects against the trace schema and return JSON-compatible report dictionaries. Decoding and schema errors raise `ValueError`. File access can raise `OSError`.

* `metrics` reports button to start, startup (start to hitbox open), active duration, open to contact, button to contact, hitstop duration, and contact to feedback and reaction. All use milliseconds. Each interval requires both endpoints.
* Each distribution has sample count `n`, `min`, `median`, `p95` (nearest rank) and `max`. Empty distributions have count zero and null statistics. Small samples can make p95 equal the largest observation.
* `inputs` splits valid presses into known and unknown outcomes. `missed_pct` uses only known outcomes. A missing start alone tells you nothing about consumption. A whiff with a recorded start counts as consumed.
* `frames` pools all recorded intervals in ms. `over_budget` counts intervals strictly longer than `budget_ms`. A long interval alone cannot identify CPU or GPU bottlenecks.
* `findings` and `caveats` describe observations and gaps. Inspect `invalid_attacks`, sample counts and input coverage before interpreting changes.

## Run a controlled comparison

Choose a primary observation before recording, such as button-to-start time. Hold hardware, build settings, input script, enemy pose, camera, seed, warmup and target rate fixed. Change one variable, such as the input sampling phase. Alternate run order, repeat the same attempts with stable IDs, and capture misses as well as successful attacks. Keep frame windows comparable. Verify hits, dropped presses, frame tails and player reactions alongside the primary result.

The comparison includes full `baseline` and `variant` summaries. Only matching IDs contribute to `paired`, and only where both sides report the metric. Check `matched_trials`, `baseline_only` and `variant_only`. Scenario labels must agree or both be omitted. Different frame targets require an explicit common budget. An override cannot make different test conditions equivalent.

Each paired distribution summarizes variant minus baseline **within each pair**. Read its `n`, `lower`, `higher` and `unchanged` counts. Frame median, frame p95 and over-budget percentage are computed within each trial before pairing. Percentage deltas include a mean in percentage points, weighting trials equally. A metric with no usable pairs is absent. Matching IDs cannot verify the setup, control for selection bias or establish that a change improves game feel.
