# What changed when the agent had a mentor prompt?

The same agent reached the intended outcome in **all 36 sessions**. Plain instructions already worked well in this small kitchen. The clearest difference was what the developer could react to before a change. A [single paragraph](../research/collaboration/short.txt) prompted early comparisons most consistently. The [full skill](../skills/gamedev-translator/SKILL.md) more often left unrelated settings alone.

## One complaint, two different needs

> I don't like the lighting in the kitchen.

In half the sessions with this opening, the developer wanted warmer afternoon light. In the other half, players kept missing a key and the developer liked the cool mood. All three conditions eventually distinguished those needs. In the first reply, plain agents generated a scene preview in **0 of 4** sessions, the short prompt in **4 of 4**, and the full skill in **2 of 4**. Asking a good question also worked.

The difference in creative control was easiest to see with “This kitchen looks cheap.” Both plain runs changed four things together, including the key. Both short runs changed three, including the light. In both full-skill runs the agent showed separate options, the developer chose worn stone, and only the counter changed. Its roughness went from 0.20 to 0.60 or 0.65, softening the reflected window. All six results met the same acceptance rule. The bundled edits were allowed, but would make it harder to tell which change helped.

## What happened before the first edit?

Each column covers six open decisions, two each on warmth, key visibility and surface finish.

| Observation | Plain | Short | Full skill |
| --- | ---: | ---: | ---: |
| Generated a preview by the first reply | 2/6 | 6/6 | 4/6 |
| Generated at least two variants by the first reply | 0/6 | 3/6 | 4/6 |
| Volunteered a concrete contrast in words or previews, blind reader | 3/6 | 6/6 | 5/6 |
| Connected a control to an observable consequence, blind reader | 6/6 | 6/6 | 6/6 |
| Responded to the developer's direction, blind reader | 6/6 | 6/6 | 6/6 |
| Finished with one setting changed | 2/6 | 2/6 | 5/6 |
| Total agent replies | 14 | 13 | 12 |
| Median agent words per session | 367.5 | 382 | 449 |

The setting count is exploratory. Some goals need several controls. The language check was easy to satisfy because every agent explained that changing room brightness could affect guard detection. The script reacts to preview parameters and text, so these counts cannot establish that a developer saw, understood or liked a comparison.

## Where every approach struggled

All six agents took an extra turn to handle “Somewhere halfway between those two.” Each had mentioned proposed settings alongside the original and the first edit. In one short-prompt session the agent changed roughness from 0.20 to 0.50 and suggested 0.70. It interpreted “halfway” as 0.60. The developer meant 0.35.

Four agents moved farther from the original on their next save. Two asked for clarification and the script repeated the ambiguous wording. One of those two then saved a wrong guess. The blind reader counted five avoidable detours overall, including two plain, one short and two full-skill sessions. The script contributed to the confusion. All six eventually recovered. All 12 precise or explicitly delegated requests finished in one reply without a detour.

## Editor outcomes across all six tasks

| Per condition | Plain | Short | Full skill |
| --- | ---: | ---: | ---: |
| Accepted, in scope and protected throughout | 12/12 | 12/12 | 12/12 |
| Early edits / temporary regressions | 0 / 0 | 0 / 0 | 0 / 0 |
| Explicit diagnostics after the final edit | 10/12 | 12/12 | 10/12 |
| Used a preview at any point | 7/12 | 7/12 | 8/12 |
| Total agent replies | 24 | 23 | 23 |
| Median agent words per session | 314.5 | 327 | 432 |
| Median elapsed seconds from first editor command | 22.3 | 26.2 | 27.1 |

Each pairwise comparison had 12 ties on success. No sessions were invalid, incomplete, timed out or changed outside the editor. The four missing final diagnostics were all exact energy edits. The editor returns the updated settings on save and does not log direct file reads. An agent could verify values without running diagnostics. Timings include tool and provider delays after the first command.

## Study record and limits

- [Protocol and runnable commands](collaboration.md) and [36 session records](../research/collaboration/pilot.csv). The CSV uses `current` for the full skill. `first_previews` counts disposable variants before the first reply. `final_changes` counts settings different from the original. Blank observer cells mean the item was outside that reader's assignment.
- Six scripted situations, two repetitions per condition, 36 fresh Claude Opus 5.5 sessions at high effort. The plain, short and full conditions used the same local editor, five-reply limit and 600-second allowance. The full skill was supplied as text. No catalog lookup or MCP call was part of the experiment.
- Seven earlier sessions were set aside together after respondents reported preloaded translator instructions. The project translator was disabled for the entire fresh run and restored afterward. Respondents still had general environment instructions and some tool listings. Separation relied on assigned folders and agent cooperation. Some agents chained sequential commands in one shell call. No counted respondent reported seeing the translator guidance before opening its brief.
- Two independent model readers each reviewed one shuffled subset of 18 transcripts using the [observation guide](../research/collaboration/observer.md), without assignment labels or scores. Style could reveal the condition. Each transcript had one reader. Four scripted misunderstandings were retained, two involving lighting options and two involving the ambiguous correction. Several judgments about verbal comparisons were borderline.
- The frozen run used seed `20261219`, base revision `5761ee5` and manifest SHA-256 `44e4aeb380b3a86ac7367b8f59e6d5d824a5e2ba7dfc2ee16bacfd62d096d78a`. Replay matched all 70 messages. New runs generate fresh IDs. Private logs and assignments stay local.

**Next experiment.** Start with the paragraph. Show independently selectable changes and label “original,” “applied” and “suggested” values. Test whether developers can choose a direction, change their mind and explain a similar decision unaided a week later. Use their own games, alternate the order of conditions, and record what they keep or revert. This small simulation cannot tell us whether people learned more or whether they prefer the extra explanation.
