#!/usr/bin/env python3
"""Preview and apply independently reviewed proposals as one human decision.

    python batches.py preview [FILE ...] [--json]
    python batches.py apply [FILE ...] --approve SHA256

See docs/batches.md. Only apply writes to data/. Neither command records reviews.
"""

import argparse
import json
import re
import stat
import sys
from pathlib import Path

import gamedev
import proposals
import research
from gamedev import DataError

ROOT = Path(__file__).resolve().parent
QUEUE = Path(".local/proposals")
REVIEW = ".review.json"


def _check_path(path, directory=False):
    """Refuse links, including dangling symlinks, junctions and shared files."""
    info = path.lstat()
    regular = stat.S_ISDIR(info.st_mode) if directory else (
        stat.S_ISREG(info.st_mode) and info.st_nlink == 1
    )
    if not regular or getattr(info, "st_reparse_tag", 0):
        raise DataError([f"{path}: unsafe file type or link"])


def _directories(root):
    for path in (root / "data", root / "data/terms"):
        _check_path(path, directory=True)
    for path in (root / ".local", root / QUEUE):
        try:
            _check_path(path, directory=True)
        except FileNotFoundError:
            return False
    return True


def _snapshot(root):
    _directories(root)
    data = root / "data"
    for path in (data / "games.json", data / "graph.json", *(data / "terms").glob("*.json")):
        _check_path(path)
    return proposals._snapshot(data)


def _names(root, files):
    names = set()
    for value in files:
        path = Path(value)
        if (path.parent not in (Path("."), QUEUE, root / QUEUE)
                or not _safe_name(path.name) or path.name.lower().endswith(REVIEW)):
            raise DataError([f"expected a proposal directly in {QUEUE}: {str(value)!r}"])
        if path.name in names:
            raise DataError([f"duplicate selection: {path.name}"])
        names.add(path.name)
    return names


def _safe_name(name):
    slug = name.removesuffix(REVIEW).removesuffix(".json")
    return (name in (slug + ".json", slug + ".json" + REVIEW)
            and len(slug) <= research.MAX_NAME and bool(gamedev.KEBAB.fullmatch(slug)))


def _select(root, names, data_sha256):
    """Take one snapshot of reviews, including rejections beside renamed drafts."""
    queue = root / QUEUE
    available, reviews, rejected = set(), {}, set()
    for path in sorted(queue.iterdir()) if _directories(root) else ():
        if not path.name.lower().endswith(".json"):
            continue
        _check_path(path)
        if path.stat().st_size > research.MAX_FILE_BYTES:
            raise DataError([f"oversized queue file: {path.name!r}"])
        if not _safe_name(path.name):
            raise DataError([f"unsafe proposal filename: {path.name!r}"])
        if not path.name.lower().endswith(REVIEW):
            available.add(path.name)
            continue
        raw = path.read_bytes()
        review = proposals._parse(raw, path.name)
        if (not path.name.endswith(REVIEW) or set(review) != set(proposals.REVIEW_KEYS)
                or not all(map(gamedev._is_text, review.values()))
                or not all(re.fullmatch(r"[a-f0-9]{64}", review[key])
                           for key in ("proposal_sha256", "data_sha256"))
                or review["verdict"] not in ("approve", "reject")):
            raise DataError([f"{path.name}: not a valid review record"])
        if review["verdict"] == "reject":
            rejected.add(review["proposal_sha256"])
        reviews[path.name[:-len(REVIEW)]] = (proposals._sha256(raw), review)

    if names - available:
        raise DataError([f"missing proposal: {name}" for name in sorted(names - available)])
    drafts, skipped = {}, []
    for name in sorted(names or available):
        if name not in reviews:
            reason = "pending"
        else:
            raw = (queue / name).read_bytes()
            sha = proposals._sha256(raw)
            review_sha, review = reviews[name]
            if review["proposal_sha256"] != sha:
                reason = "stale"
            elif review["verdict"] == "reject":
                reason = "rejected"
            elif review["data_sha256"] != data_sha256:
                reason = "stale"
            elif sha in rejected:
                raise DataError([f"{name}: an identical proposal in this queue was rejected"])
            else:
                drafts[name] = (raw, review_sha, review)
                continue
        skipped.append({"file": name, "reason": reason})
    if names and skipped:
        raise DataError([f"{item['file']}: {item['reason']} review" for item in skipped])
    return drafts, skipped


def _combine(drafts):
    """Merge additions in filename order. Never overwrite or silently deduplicate."""
    merged = {"games": {}, "terms": [], "nodes": {}, "extend": {}}
    owners = {}
    normal = {"aliases": gamedev._joined, "phrases": gamedev._phrase_key, "examples": str}
    for name, draft in drafts.items():
        for section in ("games", "nodes"):
            for key, record in draft[section].items():
                if key in merged[section]:
                    raise DataError([f"{name}: conflicting {section} id {key}"])
                merged[section][key] = record
        if {term["id"] for term in draft["terms"]} != set(draft["nodes"]):
            raise DataError([f"{name}: each new term must have its own node in this draft"])
        merged["terms"].extend(draft["terms"])
        for key, edits in draft.get("extend", {}).items():
            target = merged["extend"].setdefault(key, {})
            for field, values in edits.items():
                for value in values:
                    owner = owners.setdefault((key, field, normal[field](value)), name)
                    if owner != name:
                        raise DataError([f"{name} and {owner}: conflicting {key} {field} {value!r}"])
                target.setdefault(field, []).extend(values)
    return merged


def _check_local(draft, existing, games):
    """A draft may only use its own evidence, aliases, games, terms and the base."""
    touched = list(draft["terms"])
    for key, edits in draft.get("extend", {}).items():
        term = existing[key]
        touched.append({**term, **{field: term[field] + values for field, values in edits.items()}})
    problems = proposals._check_support(draft, touched, draft["games"])
    for term in touched:
        for game in term["examples"]:
            if game not in games and game not in draft["games"]:
                problems.append(f"game {game} depends on another draft")
        for target in term["related"]:
            if target not in existing and target not in draft["nodes"]:
                problems.append(f"related term {target} depends on another draft")
    for node in draft["nodes"].values():
        for link in node["links"]:
            target = link["target"]
            if target not in existing and target not in draft["nodes"]:
                problems.append(f"link to {target} depends on another draft")
    if problems:
        raise DataError(problems)


def _prepare(files, selected, data_sha256, skipped):
    drafts, entries = {}, []
    for name, (raw, review_sha, review) in selected.items():
        draft = proposals._parse(raw, name)
        try:
            proposals._check_shape(draft)
        except DataError as error:
            raise DataError([f"{name}: {p}" for p in error.problems]) from None
        drafts[name] = draft
        entries.append({
            "file": name, "proposal_sha256": review["proposal_sha256"],
            "review_sha256": review_sha, "review": review, "summary": draft["summary"],
            "games": list(draft["games"]), "terms": [term["id"] for term in draft["terms"]],
            "nodes": list(draft["nodes"]), "extend": draft.get("extend", {}),
            "evidence": draft["evidence"],
        })

    # Same validation stages as proposals._validate, with the expensive catalog
    # loads and lookup checks shared across all drafts.
    merged = _combine(drafts)
    changes = {}
    if drafts:
        old = proposals._load_files(files)
        changes = proposals._merge(files, merged)
        new = proposals._load_files({**files, **changes})
        existing = {term["id"]: term for term in old[0]}
        for name, draft in drafts.items():
            try:
                _check_local(draft, existing, old[1])
            except DataError as error:
                raise DataError([f"{name}: {p}" for p in error.problems]) from None
        problems = proposals._check_lookups(old, new)
        if problems:
            raise DataError(problems)

    counts = {key: len(value) for key, value in merged.items()}
    counts.update(drafts=len(entries), evidence=sum(len(d["evidence"]) for d in entries))
    manifest = {
        "version": 1, "data_sha256": data_sha256, "counts": counts, "drafts": entries,
        "changes": {name: proposals._sha256(raw) for name, raw in changes.items()},
    }
    raw = json.dumps(manifest, sort_keys=True, separators=(",", ":")).encode("ascii")
    digest = proposals._sha256(raw) if drafts else None
    return {"sha256": digest, "manifest": manifest, "skipped": skipped}, changes


def preview(root=ROOT, files=()):
    """Return the same read-only report as preview --json. No queue is required."""
    root = Path(root).resolve()
    before = _snapshot(root)
    sha = proposals._data_digest(before)
    selected, skipped = _select(root, _names(root, files), sha)
    return _prepare(before, selected, sha, skipped)[0]


def apply(root, files, approval):
    """Rebuild the batch under both proposal locks, then commit exactly once."""
    root = Path(root).resolve()
    data = root / "data"
    if not _directories(root):
        raise DataError(["no proposals to apply"])
    names = _names(root, files)
    with proposals._locked(root / QUEUE, ".reviews.lock"), proposals._locked(data):
        before = _snapshot(root)
        sha = proposals._data_digest(before)
        selected, skipped = _select(root, names, sha)
        report, changes = _prepare(before, selected, sha, skipped)
        if not selected or approval != report["sha256"]:
            raise DataError(["--approve does not match a nonempty batch. Preview again."])
        if _select(root, names, sha)[0] != selected or _snapshot(root) != before:
            raise DataError(["batch inputs changed while applying. Preview again."])
        proposals._commit(data, before, changes)
        try:
            if _select(root, names, sha)[0] != selected:
                raise DataError(["proposals or reviews changed during the write. Batch undone."])
            if _snapshot(root) != {**before, **changes}:
                raise DataError(["catalog changed during final verification. Check the outside edit."])
        except BaseException:
            proposals._restore(data, before, changes, list(changes))
            raise
    return report


def _print(report):
    manifest = report["manifest"]
    for item in report["skipped"]:
        print(f"Skipped {item['file']} ({item['reason']})")
    counts = manifest["counts"]
    print(f"Batch totals: {counts['drafts']} drafts, {counts['games']} new games, "
          f"{counts['terms']} new terms, {counts['nodes']} new nodes, "
          f"{counts['extend']} terms extended, {counts['evidence']} evidence entries")
    print(f"Catalog SHA-256: {manifest['data_sha256']}")
    for entry in manifest["drafts"]:
        print(f"\n{entry['file']}  {entry['summary']}")
        print(f"  Proposal SHA-256: {entry['proposal_sha256']}")
        print(f"  Review SHA-256: {entry['review_sha256']}")
        print(f"  Approved {entry['review']['reviewed_at']}  {entry['review']['note']}")
        for key in ("games", "terms", "nodes"):
            if entry[key]:
                print(f"  {key}: {', '.join(entry[key])}")
        for key, edits in entry["extend"].items():
            print(f"  Extend {key}: {json.dumps(edits, ensure_ascii=False)}")
        for evidence in entry["evidence"]:
            print(f"  {evidence['url']}  {evidence['supports']}")
    for name, digest in manifest["changes"].items():
        print(f"Output data/{name}  {digest}")
    if report["sha256"]:
        print(f"Batch SHA-256: {report['sha256']}")
    else:
        print("No current approved drafts.")


def main(argv=None, root=ROOT):
    parser = argparse.ArgumentParser(prog="batches.py", description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    show = commands.add_parser("preview", help="inspect the batch without writing anything")
    show.add_argument("--json", action="store_true")
    write = commands.add_parser("apply", help="apply the exact batch approved by a person")
    write.add_argument("--approve", type=proposals._digest, required=True, metavar="SHA256")
    for command in (show, write):
        command.add_argument("files", nargs="*", metavar="FILE", help="default: all current approvals")
    args = parser.parse_args(argv)
    try:
        if args.command == "apply":
            _print(apply(root, args.files, args.approve))
            print("Applied locally. Run the tests and inspect the diff before committing.")
        else:
            report = preview(root, args.files)
            if args.json:
                print(json.dumps(report, ensure_ascii=False, indent=2))
            else:
                _print(report)
                print("Preview only. Nothing changed.")
    except (DataError, OSError) as error:
        for problem in getattr(error, "problems", [str(error)]):
            print(f"error: {problem}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8")
    sys.exit(main())
