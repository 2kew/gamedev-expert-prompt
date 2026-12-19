# Interpreting a compound request

Use one sentence to describe an event, its intended effect and anything that must stay unchanged. The offline analyzer in [intent.py](../intent.py) proposes options and observable checks for recognized combinations. Compare those proposals with the original request before making changes.

## Try a landing

```sh
python answer.py "Make the landing feel heavy, but keep my momentum, skip wall jumps, and let me jump again immediately" --json
```

The movement controller still owns travel. Try an in-place knee bend or a brief hip dip over the running stride. Check the following cases with no other forces on level ground.

| Input | Expected result |
| --- | --- |
| Ordinary low or high jump, at slow or fast speed | One landing response. Horizontal speed matches its value at contact in all four combinations. |
| Wall jump followed by a normal jump | Skip the first landing response. Play the second normally. |
| Legal jump on the contact tick or halfway through the blend | Launch once immediately and cancel the old pose. |
| Walk across a stair seam | No landing event. |

“Skip wall jumps” applies to the landing response. The wall jump itself stays available. An immediate jump on contact can work without storing early input. Ask separately about a press **before** touchdown if it should count. The [composer](compose.md) supplies the numerical landing cases and handles conditional braking.

## Other combinations

| Request | What to check |
| --- | --- |
| Show a flashlight beam in dust without making the bulb glow or washing out the room. | Block the beam with a door. Compare bulb brightness and a dark wall outside the cone with the effect off and on. |
| Sunlight coming through trees in a misty forest. | Close one gap in the canopy. Check that only the corresponding shaft disappears. |
| The scene looks too clean. Make it cinematic and slightly gritty. | Compare color, atmospheric depth and grain one at a time. Check silhouettes and interface text during a pan. |
| Make hammer hits heavy without screen shake. | Compare a hit and a miss. Count one set of impact cues on contact and zero camera impulses. |
| Guards should only investigate where they last saw me. | Move behind cover. Confirm that the stored position stays fixed until the next sighting. |
| Feet float and slide on stairs. | Observe the planted foot through stance and lift-off on uneven steps. |
| The camera clips through walls and snaps back. | Test clearance on approach and return speed at two frame rates. |
| Keep speech clear over music without lowering effects. | Overlap two lines and cancel one. Music should recover when the other ends. |

## For maintainers

`intent.analyze(query, rows, terms)` takes loaded vocabulary rows and catalog records. It performs no file or network access and returns a JSON-compatible object.

- When `matched` is false, continue ordinary lookup. Positive alternatives such as “a beam or a halo” stay with the existing disambiguation path.
- `terms` contains exact glossary names, and `mechanics` contains catalog IDs. `excluded_terms` and `excluded_mechanics` separate vetoes from selections. A state-specific bypass belongs in `exceptions`.
- Read `requirements`, `exclusions`, `exceptions`, `assumptions` and `questions` together. Resolve conflicting goals before applying a proposal. A `landing_mode` of `pose` requests the composer's zero-braking cases.
- Each option contains a `title`, `approach` and `tradeoff`. The `checks` describe proposed tests for the project. They give no evidence that a game implements that approach or that any engine test ran.

The parser recognizes a limited set of English phrases. It can miss unusual wording, nested conditions or the scope of a long list. A match for one part of a request does not guarantee coverage of every clause. Preserve project-specific exceptions explicitly. Add positive, negated and nearby unrelated cases to [the focused tests](../tests/test_intent.py) when extending the rules.

```sh
python -m unittest discover -s tests -p test_intent.py
```
