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

## Standing approval

Automatic publication is off in fresh clones and unavailable in the installed game copy. A maintainer can opt a trusted Git source checkout into publication on its current branch and single `origin`. This grants continuing permission to **commit and push** qualifying catalog additions and the generated field guide. Before enabling, verify that pushes to this branch cannot trigger a deployment, including through external integrations.

```sh
python autopublish.py enable
python autopublish.py status
python autopublish.py disable
```

The last command revokes the local grant. Settings are ignored by Git and bound to the checkout, branch and remote. Enabling alone schedules nothing. Use the [scheduled procedure](research.md#instructions-for-a-scheduled-run) in a trusted Codex job. Other agents and MCP clients have no publication authorization.

1. Each draft must pass validation and independent source review against the current catalog. Keep incomplete, stale and rejected work private. The default preview covers only current approvals.
2. A fresh read-only Codex reviewer checks the **entire eligible batch**, all sources, editions, proposed rules and combined preview. The coordinator uses only that reviewer's explicit positive verdict and exact digest. A digest identifies bytes. The local software cannot authenticate reviewer identity or prove that anyone read a page.
3. Run `python -B autopublish.py run --verified-batch SHA256` only after both checks. The scheduler limits publication to one run per day. The CLI enforces the size of each batch, not a daily quota. The per-batch limit is 30 new games and 45 affected terms including extensions. Every draft must add games. Each source must be a public HTTPS URL without credentials, port, query or fragment. Name each illustrated term alongside the exact title and observation for that game in its evidence. Check URLs and observation text for sensitive data during review. Extensions may add examples only. Changes to existing wording, code, settings and deployments are outside the grant.
4. The command requires a clean checkout synchronized with the authorized remote branch. It builds and tests an isolated copy before updating the catalog and guide. It checks the outgoing commit and pushes only that revision. Its commit message records the batch digest. A workflow directory with tracked jobs prevents automatic publication.

**Recovery.** Stop on any failure. Run `git status -sb`, inspect `git log -1`, the remote branch and the batch preview before resuming. A failed commit can leave local edits. A failed push can leave a local commit. Never reset other work, remove locks automatically or push an unexpected outgoing commit. Resolve discrepancies manually. See [recovery limits](proposals.md#limits).

## Apply a human decision

Manual application requires a person to approve the exact **Batch SHA-256**. Scheduled jobs never call the manual command. Replace `SHA256` below with the approved 64-character value and use the same selection as in preview.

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
