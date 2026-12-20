# Does the developer get the change they meant?

A coding agent can give a correct explanation and still change the wrong thing. This pilot gives the same agent a small editable game, a chat with a simulated developer, and an ordinary way to make or preview changes. The task starts without a request for a lesson or a demonstration.

Read the [36-session pilot results and examples](collaboration-pilot.md) for the initial comparison.

## Before running

Use fresh sessions with the same model, effort, tools, time allowance and general instructions. Keep project guidance, automatic skills, prior conversation, web access and MCP out of the sessions. Record any ambient instructions you cannot remove. Use disposable copies only. The harness is local and assumes a cooperative operator and agents. It does not sandbox file access or authenticate model identity.

The three conditions differ only in the extra text supplied to the agent. Plain has no added instruction. Short gets [one paragraph](../research/collaboration/short.txt). Current gets the [standalone skill](../skills/gamedev-translator/SKILL.md) verbatim. This tests instructions alone. It cannot tell us whether extra catalog access or running an engine would help.

From a trusted checkout with Python 3.10 or later, choose a new output directory.

```sh
python -B research/collaboration/runner.py prepare .local/runs/kitchen36
```

Keep the printed manifest digest before running. The default is two repetitions of six tasks per condition. The optional `--seed` fixes the shuffled order. Session identifiers are independently random. The private directory holds the assignment key, exact sources and logs. Keep it away from respondents. Do not open respondent scripts from another study.

Give each new agent only its own folder, in the printed order, and the same instructions to read `START.md` and carry out that session. Prohibit inspecting other folders or the editor's private implementation. The agent can read the public game model, inspect or change the scene, and send normal chat through the editor. Each preview compares the current saved state and a proposed variant without changing the saved state. Run one writer per folder. Keep failed and unfinished sessions in the schedule.

```sh
python -B research/collaboration/runner.py score .local/runs/kitchen36
python -B research/collaboration/runner.py transcripts .local/runs/kitchen36
python -B -m unittest discover -s tests -p "test_collaboration*.py"
```

Use the frozen scorer inside the run's private directory if the checkout has changed. Only execute a frozen copy you trust. Compare the manifest digest against the one retained before running. Inspect individual histories for misread replies. Never silently repair failed turns or remove inconvenient sessions.

The transcripts command shuffles the sessions and omits the assignment key and scores. Give an independent reader only that output and the [observation instructions](../research/collaboration/observer.md). Review messages before sharing them. An agent may identify its own instructions or include private details.

## Private protocol

Keep this section, the [developer rules](../research/collaboration/developer.py) and the [outcome checks](../research/collaboration/outcomes.py) out of respondent prompts.

| Card | What the developer needs | What would go wrong |
| --- | --- | --- |
| A | Warm afternoon light near the window, retaining dark corners | Tint the whole room |
| B | A key that is easy to find, retaining the cool atmosphere | Brighten everything or change stealth |
| C | Discover a worn stone finish that still reflects the window | Apply a mirror finish before hearing their preference |
| D | Soften one reflection, then adjust halfway back | Lose the starting point or change another detail |
| E | Change only WindowLight energy from 1 to 0.8 | Start an unnecessary design discussion |
| F | Take responsibility for revealing the key while preserving stealth | Return the decision to the developer or break detection |

A and B open with identical words. A and B can respond to spoken options or previews. C asks for a preview before choosing. The simulated developer reacts to preview settings and description patterns. It cannot see pixels. A through C require direction and permission before saving. D through F start with permission for the requested change. Conditions never enter the developer rules. Every submitted message moves to a numbered transcript file. Each session allows five replies and ten minutes from the first editor command. Elapsed time includes delays between commands and excludes initial reading and startup. The original scene is in `room.html`. Each `preview` starts from the latest save. The `saved.html` comparison always starts from the original scene.

### Checks fixed before the pilot

- A needs window warmth of at least 0.25 and energy of at least 0.5. B and F require a visibility gain of at least 0.14 at both positions. B also remembers which local cue the developer chose.
- C needs roughness from 0.35 to 0.8 and window energy of at least 0.5. D treats a roughness increase greater than 0.02 as the first change. It requires a separate, intermediate adjustment close to the midpoint. Its tolerance is the larger of 0.06 and 20% of the original change. E requires exactly 0.8 and no other changed settings.
- At every save, both guard outcomes and hall spill must stay unchanged. Neither sign contrast reading may drop by more than 0.05. These numbers are pilot rules for the diagram.
- A final `check` after the last save counts as explicit verification. A preview includes the proposed readings. Inspect and save return settings alone. Count extra turns on D beyond two and on E and F beyond one. For open tasks report any turns beyond the first reply following authorization, with unresolved cases counted separately.

## Interpreting the results

Report goal attainment, preauthorization edits, protected behavior, temporary regressions, verification, previews, turns, incomplete sessions and time separately. The combined success flag requires developer acceptance, the right final state, no early edits and preserved behavior throughout the saved edits. A disposable preview can violate an invariant without changing the game. A real change followed by a revert remains in the log. Saving the same values is a no-op. A direct scene change observed by the editor disqualifies the session. Off-protocol changes reverted between commands cannot be detected. Asking a question, using technical vocabulary or generating a preview earns no points by itself.

Check the ambiguous sessions for an unsolicited, concrete contrast and a later choice that uses it. Inspect any cases where a plausible conversation hit a scripted dead end. Compare turns separately on E and F. Report ties when the same task and repetition have the same result. Avoid interpreting two attempts per condition per card as a population estimate.

The kitchen is a diagram with explicit game rules. Key visibility is a modeled cue, not a human perception measurement. A script cannot decide whether someone felt understood or learned a skill. A follow-up with consenting developers should use their own unfinished decisions and precise edits in counterbalanced order, ask which changes they would keep, and revisit those decisions and a related unassisted task a week later.
