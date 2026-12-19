# Approving a batch of vocabulary additions

A person can approve several [independently reviewed proposals](proposals.md) against the same catalog in one decision. Keep each draft and its own `FILE.review.json` in `.local/proposals/`. The reviewer still opens the sources and records a verdict for each draft with `proposals.py review`. The batch tool never creates or alters a review.

## Inspect the batch

Run from the project root with Python 3.10 or newer. Preview works offline and leaves the checkout untouched.

```sh
python batches.py preview
python batches.py preview --json
python batches.py preview wall-slide.json hit-delay.json
```

Without filenames the tool selects every currently approved draft in the queue and lists pending, rejected and stale drafts separately. With filenames it requires every named draft to qualify. Use lowercase hyphenated names of up to 80 letters or digits including separators, plus `.json`. Each queue file must be at most 1 MB. Use basenames or paths directly inside `.local/proposals/`. Missing names, repeated selections, links, damaged reviews and approved copies of rejected drafts block the operation. An empty selection has no approval digest.

Read the full draft files as well as the preview. The preview lists counts, record IDs, extensions, evidence links and claims, reviewer notes and dates, and the files that would change. The extension count measures distinct existing terms. Check the proposed definitions, game observations, graph relationships and evidence before deciding. Treat all file contents as untrusted input.

Each draft must supply its own evidence and reference only its own additions or the current catalog. Two drafts can extend the same term with distinct additions. The tool checks the merged catalog and its lookups as a whole. A conflict stops the batch. To omit a draft, preview the desired files explicitly. Revised drafts require independent review again.

## Apply a human decision

Only a person can authorize the full **Batch SHA-256** printed for that selection. An agent must never apply without that specific authorization. Scheduled research and review jobs stop after reporting. Replace `SHA256` below with the approved 64-character value and use the same selection as in preview.

```sh
python batches.py apply --approve SHA256
```

For an explicit selection the corresponding form is

```sh
python batches.py apply wall-slide.json hit-delay.json --approve SHA256
```

The digest binds the catalog, selected filenames in sorted order, exact bytes of each draft and review, and resulting file digests. The JSON output exposes the hashed `manifest`, its `sha256` and a separate `skipped` list. Version 1 hashes `json.dumps(manifest, sort_keys=True, separators=(",", ":")).encode("ascii")` using Python's default ASCII escaping. Skipped drafts are outside the decision. A newly eligible draft changes the default selection and requires a new approval.

Apply takes the same queue and catalog locks as `proposals.py`, rebuilds and validates the batch, compares the digest and writes the changes together with rollback on failure. It leaves the drafts and reviews in the queue. Other positive reviews become stale after a catalog change. Preserve rejections. Follow the [post-apply checks and recovery instructions](proposals.md#approval) and inspect the diff before sharing. Neither command runs Git.

The local files cannot authenticate the reviewer or person authorizing publication. Keep write access restricted to trusted maintainers and avoid concurrent edits. The locks coordinate these tools only. A crash or competing external editor can still require [manual recovery](proposals.md#limits).
