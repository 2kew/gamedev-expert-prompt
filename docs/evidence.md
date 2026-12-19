# Game examples for glossary terms

A glossary term can cite multiple games. One game can document many terms, each with its own claim and source. Searching a game title in the **Glossary** includes its observations even if the game has no separate **Games** entry.

Open [the field guide](../index.html) locally or run `python pipeline.py status --json`. Under `glossary.game_evidence`, inspect `missing_terms`, `by_topic` and `with_two_or_more_games`. Coverage counts distinct glossary entries with a published observation. Another link for a covered term increases depth only. Game counts are based on normalized titles, so a named edition, conversion or mod may count separately.

## Coverage of the expanded glossary

All 10,919 glossary terms have a reviewed observation. The 120,935 observations cover 120,933 distinct term and game combinations and cite 41,356 source URLs after normalization. The 40,324 labels include editions, mods, demos, traditional games and game-specific research projects. 5,524 terms have more than one game label. A single source can document many games.

The **Games** search tab in the field guide indexes the 5,579 games linked directly to mechanics. The separate [Games directory](../profiles/index.html) in the top navigation has 505 detailed profiles. Search the **Glossary** for the wider collection. The 6,963 glossary terms that also have a mechanics record share one node in the atlas. Together with 99 additional mechanics, these records give 11,018 distinct concepts.

## Coverage of the original glossary

On December 18, 2026, the first review covered all 1,198 original terms across 80 topics. It produced 589 observations of behavior, 474 of implementation and 135 of production, drawing on 796 distinct sources. The 304 normalized game labels include editions, mods, ports and sample projects. The mechanics catalog has its own coverage counts.

Codex researchers collected examples and separate Codex reviewers checked each against its glossary definition and source. Reviewers supplied corrections or requested replacements when the evidence fell short. Some sites blocked direct access. Where the passage was available in an indexed or saved copy, reviewers could compare that text with the claim. See the source and locator on each entry to check its scope. This initial review was a repository change. The two-review packet process below governs subsequent automatic additions.

## Arcade records and new topics

The [arcade table](../vocabulary/arcade.md) adds 18 terms. Its 14,964 observations describe the configuration of 1,236 machine entries. A separate Codex review parsed the pinned XML independently and checked the wording and locator for each observation. They share one [MAME archive](arcade.md). This is configuration evidence only. The claims do not establish a game's original hardware or in-game behavior.

The [specialist table](../vocabulary/specialists.md) adds editorial definitions and proposed tests. Missing game examples remain visible in the research queue. `glossary.original` tracks the first edition separately, and `glossary.emulated_configuration_links` counts the arcade observations within the overall total.

With separate records for both editions, the short names `Portal`, `The Last of Us`, `Last of Us` and `TLOU` now select the original games. Use `Portal 2` or `The Last of Us Part II` for the sequels.

The [platform table](../vocabulary/platforms.md) covers another 13 terms. Across the glossary, `glossary.advertised_feature_links` counts 89,603 [Steam category records](storefront.md). An advertised feature may depend on edition or platform. A separate observation may cite the publisher's description of the same game. Both a direct link and an archived copy of a page can refer to the same evidence.

The [gameplay patterns](../vocabulary/patterns.md) add 5,478 terms. Each pairs two different games with the same design concept. The 10,956 observations count under `glossary.publisher_passage_links`. Separate Codex review compared the proposed examples with the pinned publisher descriptions and removed or narrowed unsupported claims. Some short descriptions establish only that a feature exists. Implementation steps, parameters and tests are proposals. The graph repeats these examples without adding to the glossary count. The [profile audit](profiles.md) can verify the source ranges offline.

## Reading a mechanic alongside the glossary

A game can demonstrate several different mechanics. Look for the observation attached to that particular mechanic. When it has a scoped record, use its source, locator and review date in place of the game's general note. For instance, the Celeste 64 checkpoint example cites map spawning code, while its dialogue example cites a conversation counter. A promotion preserves the original glossary entry and its other examples. Counting the glossary and the linked mechanics separately prevents a second copy of that same observation from inflating the glossary total.

The specialist expansion uses the same independent review process as the original glossary. Some sources describe a particular port, mod, sample game, developer tool or bundled library. A source file establishes what the inspected code does. Establishing whether a shipped game actually runs it requires additional evidence. A measurement or calculation applies only to its stated inputs. Look for the game label and locator before inferring runtime behavior.

## Checking production examples

Some examples concern an external study or a production exercise. For **Tree testing**, the participants navigated a [Magic: The Gathering singles catalog](https://www.awirthux.com/yhp-ia). The study concerns finding cards in that catalog. The in-game settings menu is a separate proposed exercise.

For **Gamut warning**, we independently tested [2048's two tile colors](https://github.com/gabrielecirulli/2048/blob/478b6ec346e3787f589e4af751378d06ded4cbbc/style/main.css#L331-L348) for print. We used Pillow 13.0.0 with Little CMS 2.19, sRGB input and output, relative colorimetric intent for both transforms and the Agfa Swop Standard proof profile. The SHA-256 of the Windows `RSWOP.icm` file was `48d1cfdccf06dabfecf0c2b535eacd8a5f49560f0182691cdd713b6389a30510`.

With soft proofing enabled, the 64 tile's `#f65e3b` mapped to RGB (230, 71, 52). Turning on the gamut alarm replaced that result with (127, 127, 127). The 2 tile's `#eee4da` stayed at (247, 230, 212) in both runs. A second reviewer reproduced both results. This test concerns preparing the palette for print and makes no claim about the developer's workflow.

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
