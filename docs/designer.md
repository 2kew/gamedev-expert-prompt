# System designer

Open [System designer](../designer/index.html) directly from the checkout. The page reads bundled classic scripts and works offline without a server. Keep the guide, profiles, labs and designer directories together.

## Build a brief

1. Write the player outcome and what must stay unchanged. **Try an example** previews a late jump or a drill vent. Confirm once to add its editable fields.
2. Search for a guide term and choose **Include**, or bring evidence from another tool. A search alone never adds evidence. Use **Up** and **Down** to change the order. Lab evidence includes a replay link.
3. Use **Draft check** on evidence to create a proposed test. Edit Given, When, Then, conditions, comparator, threshold and unit. Confirm the threshold after testing it. Removing a source offers to detach its checks or remove them too.
4. **Edit details** opens scope, states, transitions and acceptance checks. Enter states on separate lines or separate them with commas. Higher integer priorities run first. Blank priority means zero. Ranges include both endpoints.
5. Review the prompt and any open assumptions. On narrow screens **View preview** opens the Markdown panel. Escape closes it. Copy selects the text for manual copying if the browser blocks clipboard access.

The editor checks required fields, state membership, finite numbers and inverted ranges. For matching owners, states and triggers at equal priority, different results or exit states conflict when their inclusive ranges intersect on the same metric and unit. An unconditional guard covers all values. Free text and incomparable metrics require human review. The editor cannot verify gameplay, prose, performance or unit conversions. Blocking issues disable the final prompt actions. JSON recovery and the preview remain available.

## Save and transfer

**Save locally** writes and reads back a versioned snapshot under `gamedev.designer.v1`. Saving is explicit. The designer uses Web Locks to coordinate writes from tabs sharing an origin. Without locks or writable storage, use **Export JSON** for recovery. File origins may use isolated storage. **Session only** means edits need a recovery export before leaving. Keep a copy outside the browser. Both JSON and Markdown contain plain text, including private notes. Check them before sharing.

**Export JSON** includes the full draft and evidence. **Import JSON** previews additions, duplicates and conflicts before a merge. Choose local, incoming or both for each conflict. Keeping both appends alternate prose or assigns new row IDs and remaps incoming transition references. A changed local save requires another review. **Undo** restores the preceding session snapshot, including after a merge. Save again to persist the undo.

Public links carry validated IDs and settings. File imports never navigate to the supplied route. If another tool has isolated storage, export its recovery JSON and import it here. Existing guide and lab snapshots can be reviewed when visible to this page. The page reads the legacy stores without writing them. Historical comparisons with incomplete or incompatible metadata appear as separate records without replay. Long records can span several text fields. The total file size limit still applies. Restore missing packs and retry with the original file when an import fails.

The version 1 envelope uses `route.page = "designer"`, an empty route ID, ordered items and an optional draft. Notes and check sources use the canonical item key. Numeric editing fields use strings to allow incomplete work. Files are limited to 4 MiB, text fields to 16 KiB of UTF-8, nesting to 12 levels, and each evidence, rule or check list to 2048 rows.

## Offline tests

Use an existing Chrome installation and make `playwright-core` available through Node’s module search path. Set `GUIDE_CHROME` to the browser executable, then run `node --test tests/designer.test.js`. Each test starts an isolated offline browser context. The suite skips browser cases if the executable variable is unset.
