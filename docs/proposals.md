# Proposing vocabulary additions

Research can suggest new games and vocabulary. [proposals.py](../proposals.py) keeps each suggestion in a separate file until a second reviewer has checked its sources and publication is authorized. [Standing approval](batches.md#standing-approval) is available separately for qualifying batches. The single-proposal tool needs Python 3.10 or newer, works offline and never runs git.

| Step | Who | Command |
| --- | --- | --- |
| 1. Write and validate | Researcher | `python proposals.py check FILE` |
| 2. Open the sources and record a verdict | Independent reviewer | `python proposals.py review FILE --verdict approve --note "TEXT"` or `--verdict reject` |
| 3. Approve this exact file | Person | `python proposals.py apply FILE --approve SHA256` |

For scheduled or delegated review, append `--expect-proposal PROPOSAL_SHA256 --expect-data CATALOG_SHA256` to the review command with the two hashes independently returned by the reviewer. The command rejects a partial or mismatched pair. Leave both off only when reviewing interactively. Several current approvals can be [previewed and applied together](batches.md).

Only `apply` changes `data/`. Exit code 0 means success, 1 means refused and 2 means the command was typed incorrectly. Keep proposal files outside `data/`, for example in the ignored `.local/` folder.

## File format

A proposal is one UTF-8 JSON object. All keys are required except `extend`. Use empty objects or arrays for sections with nothing to add.

```json
{
  "summary": "One line a person can approve or turn down.",
  "games": {"game-id": {"title": "", "observation": "", "url": "https://", "reviewed": "YYYY-MM-DD"}},
  "terms": [{"id": "term-id", "...": "every field of a full term"}],
  "nodes": {"term-id": {"intent": "", "links": [{"type": "", "target": "", "why": ""}], "techniques": [""], "tests": [""]}},
  "evidence": [{"url": "https://", "supports": "What this source shows about the named term."}],
  "extend": {"existing-term-id": {"phrases": [], "aliases": [], "examples": []}}
}
```

Games, terms and nodes use the record format in [CONTRIBUTING.md](../CONTRIBUTING.md). These stricter rules also apply:

- **New records only.** An existing game or term ID is refused. `extend` can append phrases, aliases and game IDs to an existing term. Any field you leave out stays as it is. Nothing can be replaced or deleted.
- **Complete terms.** Each new term needs at least one example game and a node with at least one link, technique and test. Techniques must already exist in `graph.json`.
- **Linked games.** Each new game must be an example of at least one term.
- **Matching evidence.** Each new game's `url` must appear in `evidence`. Each new or extended term must be named in at least one `supports` text by its name, ID or an alias.
- **Working lookups.** Every new name and phrase must lead to its own record. Every existing name and phrase that worked before must still work.
- **Clean JSON.** Unknown keys, repeated keys, additions that are already present, and control or invisible characters are refused. Line breaks inside strings count as control characters.

New terms go into `data/terms/discoveries.json`. Extensions go into the file that already holds the term. The proposal cannot choose a path.

## Review

The reviewer should be someone other than the author, working from the proposal and its sources. Before approving:

1. Open every evidence URL. Confirm that it shows what `supports` says and that each game observation goes no further than the source.
2. Confirm that the term is established. If it is descriptive shorthand, its definition should say so.
3. Compare nearby terms. Prefer `extend` if the idea already exists.
4. Put what was opened and confirmed in `--note`, on one line. For a rejection, say what must change.

The verdict is saved beside the proposal as `FILE.review.json`, with the SHA-256 of the proposal and of all data files. `approve` runs the full check first. `reject` also works on an invalid file. Rejection stands until the draft changes, even after other additions to the catalog. Keep rejected sidecars in the queue so that a byte-identical copy under another name cannot be approved. A later review of revised content replaces the old record.

Only one review or apply can run in a proposal folder at a time. If another writer is running, let it finish and check the result. After an interruption, verify no writer is active and inspect the proposal and sidecar before removing a leftover `.reviews.lock`.

## Approval

Run `check` again. It prints the proposal's SHA-256, additions, evidence, review note and whether that review is still current. Read the JSON file too, because `check` does not print full definitions or observations. To approve, pass the full digest to `apply`.

`apply` refuses a missing, negative or damaged review, a different digest, and any change to the proposal or to any data file since the review. It validates again on a temporary copy, then writes. If a write fails, it puts the original files back. Afterward, run the tests, inspect the diff and commit yourself:

```sh
python gamedev.py check
python build_guide.py
python build_guide.py --check
python -m unittest discover -s tests
git diff -- data web/catalog.js
```

## Limits

- The tool checks structure, not truth. It never opens a URL. It also cannot tell whether the reviewer was independent or whether a person typed the approval. Single-file `apply` requires an explicit human decision. Scheduled publication uses the separate batch command.
- Applying one proposal makes other positive reviews stale, because links and lookups depend on the whole catalog. Review those proposals again. A checkout that changes line endings has the same effect.
- Only exact names and phrases are checked against the old catalog. Try a few paraphrases with `search` during review.
- A crash or power loss during `apply` can leave `data/.proposals.lock` and `*.proposal.tmp` files behind, possibly with some files updated. Later applies are then refused. Make sure no apply is running, compare `data/` with version control, and only then delete the leftovers.
- The final write is checked for outside edits, but another program that saves the same file at that exact moment can still lose its edit. Avoid editing `data/` during `apply`.
- Review dates on extended terms and on the graph are not advanced. Update them by hand after reviewing those records in full.
