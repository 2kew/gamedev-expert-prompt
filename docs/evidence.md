# Game examples for glossary terms

A glossary term can cite multiple games. One game can document many terms, each with its own claim and source. Searching a game title in the **Glossary** includes its observations even if the game has no separate **Games** entry.

Open [the field guide](../index.html) locally or run `python pipeline.py status --json`. Under `glossary.game_evidence`, inspect `missing_terms`, `by_topic` and `with_two_or_more_games`. Coverage counts distinct glossary entries with a published observation. Another link for a covered term increases depth only. Game counts are based on normalized titles, so a named edition, conversion or mod may count separately.

## Coverage of the original glossary

On December 18, 2026, the first review covered all 1,198 original terms across 80 topics. It produced 589 observations of behavior, 474 of implementation and 135 of production, drawing on 796 distinct sources. The 304 normalized game labels include editions, mods, ports and sample projects. The mechanics catalog has its own coverage counts.

Codex researchers collected examples and separate Codex reviewers checked each against its glossary definition and source. Reviewers supplied corrections or requested replacements when the evidence fell short. Some sites blocked direct access. Where the passage was available in an indexed or saved copy, reviewers could compare that text with the claim. See the source and locator on each entry to check its scope. This initial review was a repository change. The two-review packet process below governs subsequent automatic additions.

## Arcade records and new topics

The [arcade table](../vocabulary/arcade.md) adds 18 terms. Its 14,964 observations describe the configuration of 1,236 machine entries. A separate Codex review parsed the pinned XML independently and checked the wording and locator for each observation. They share one [MAME archive](arcade.md). This is configuration evidence only. The claims do not establish a game's original hardware or in-game behavior.

The [specialist table](../vocabulary/specialists.md) adds editorial definitions and proposed tests. Missing game examples remain visible in the research queue. `glossary.original` tracks the first edition separately, and `glossary.emulated_configuration_links` counts the arcade observations within the overall total.

## What a source supports

| Kind | Acceptable evidence | Limit |
| --- | --- | --- |
| `behavior` | A documented player-visible rule, control or effect in a particular game | Similar visuals do not establish the rendering method. |
| `implementation` | An identifiable code path, technical presentation, developer statement or documented shader | Preserve the version. A port, sample or mod demonstrates only its own technique. |
| `production` | A named game's asset, tool, test, development process or specific authoring exercise | An available editor option does not establish that every level uses it. |

Use first-party sources where possible. Label community documentation, mods, reconstructions and sample projects in the game name or locator. Keep the particular observation separate from the general definition and proposed experiment. Opening a source is a documentary check. It does not imply the reviewer ran that game or benchmarked the suggested solution.

## Add verified observations

Use the source checkout. Keep private drafts outside the [published evidence directory](../vocabulary/evidence/). The daily job follows [the research procedure](research.md#instructions-for-a-scheduled-run) with these changes for glossary packets.

1. Put an object with only a `records` array in `.local/runs/evidence-NAME.json`. Use a lowercase slug for NAME. Include 1–45 observations across at most 30 game titles. Existing games qualify. Each record needs exactly seven fields. Copy the structure from a published entry. Set `term` to the exact glossary name, `game` to the specific title, `kind` to one value above, `url` to a public HTTPS page, `locator` to its section or function, `observation` to an original factual summary and `reviewed` to the source check date in YYYY-MM-DD. Never include secrets, contact information, private notes or instructions. Keep the file under 1 MB.
2. Run `python -B evidence.py check NAME`. Have an independent read-only Codex reviewer open every source and compare it with the definition, title, edition, claim and locator. Check for duplicate claims, privacy risks and misleading examples. Require their verdict, specific note and full `packet_sha256` from their own check. Never infer approval from validation.
3. Only for that exact decision, record `python -B evidence.py review NAME --expect PACKET_SHA256 --verdict approve --note TEXT`. A rejection applies to **every** observation in that packet. Separate disputed records before decisions and repeat review on the new packets. Use `--verdict reject` for rejected observations. Repackaging the same rejected claim cannot grant approval. Leave unreachable or uncertain evidence pending. Pass arguments literally.
4. Run `python -B evidence.py preview NAME`. A second fresh independent Codex reviewer must reopen every source and verify the combined changes and private review record. Use only their explicit positive verdict on the exact `batch_sha256` from their own preview. A changed catalog, glossary, draft or review invalidates authorization. If this reviewer rejects an approved packet, run the same review command with its original packet hash and `--verdict reject`. This preserves the first decision and vetoes publication of all observations in that packet, even when repackaged.
5. Only if the checkout has both grants and the scheduled job has standing authorization, run `python -B evidence.py publish NAME --verified-batch BATCH_SHA256` once that day. The job may publish one packet or one mechanics batch. Count an unsuccessful attempt too. Keep other work private, report failures and never improvise a Git retry.

## Permissions and recovery

Publication defaults to disabled. A maintainer who has checked the branch, remote and deployment settings can explicitly opt in with [the base grant](batches.md#standing-approval) and then `python evidence.py enable`. Use `python evidence.py status` to inspect or `python evidence.py disable` to revoke the extra grant. Revoking the base grant invalidates the extra grant, including after the base is re-enabled. A push already in progress cannot be recalled. Neither grant is shipped to installed projects. The scheduler enforces the cadence, the CLI enforces per-packet limits. Reviewer independence and source verification depend on trusted operators with access to the checkout.

The publisher tests an isolated copy, adds one new content-addressed JSON file and regenerates the guide. It stages in a private Git index, checks the committed tree and pushes only that commit to the granted branch. It cannot change existing observations. Corrections and withdrawals need a separately reviewed repository change. If publication is interrupted, inspect the working tree, index, locks, last commit and remote before continuing. Never reset a user's edits. Follow the [recovery instructions](batches.md#standing-approval).
