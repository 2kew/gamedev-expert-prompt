#!/usr/bin/env python3
"""Check, review and apply proposed additions to the vocabulary in data/.

Standard library only and offline. A proposal adds games, terms and graph nodes, or extends
existing terms. It can never replace or delete a record. See docs/proposals.md.

    python proposals.py check FILE
    python proposals.py review FILE --verdict approve --note "What was verified, and where"
    python proposals.py apply FILE --approve SHA256

Only apply changes data/, and no command runs git.

Exit codes: 0 success, 1 refused, 2 bad usage. A refusal leaves data/ as it was, or names any
file that could not be restored.
"""

import argparse
import contextlib
import hashlib
import json
import os
import re
import sys
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path

import gamedev
from gamedev import DataError

NEW_TERMS = "terms/discoveries.json"
LOCK = ".proposals.lock"
MAX_FILE_BYTES = 1_000_000
SECTIONS = {"summary": str, "games": dict, "terms": list, "nodes": dict, "evidence": list}
KINDS = {str: "a non-empty string", dict: "a JSON object", list: "a JSON array"}
GAME_KEYS = (*gamedev.GAME_TEXT, "aliases")
TERM_KEYS = (*gamedev.TERM_TEXT, *gamedev.TERM_LISTS, "plan")
PLAN_KEYS = ("question", *gamedev.PLAN_LISTS, "cases")
NODE_KEYS = ("intent", "links", "techniques", "tests")
EXTEND_KEYS = ("phrases", "aliases", "examples")
REVIEW_KEYS = ("proposal_sha256", "data_sha256", "verdict", "note", "reviewed_at")


# --- Reading ----------------------------------------------------------------


def _sha256(raw):
    return hashlib.sha256(raw).hexdigest()


def _read_local(path):
    """Only review regular, bounded queue files, never linked copies."""
    if (path.resolve() != path.absolute() or not path.is_file() or path.stat().st_nlink != 1
            or path.stat().st_size > MAX_FILE_BYTES):
        raise DataError(["expected an unlinked local proposal or review up to 1 MB"])
    return path.read_bytes()


def _hidden(value):
    """Yield strings with control or invisible characters, which could mislead a reader."""
    if isinstance(value, str):
        if not value.isprintable():
            yield value
    elif isinstance(value, dict):
        for item in (*value, *value.values()):
            yield from _hidden(item)
    elif isinstance(value, list):
        for item in value:
            yield from _hidden(item)


def _parse(raw, label):
    """Return the JSON object in raw, refusing repeated keys and hidden characters."""
    try:
        value = json.loads(raw.decode("utf-8-sig"), object_pairs_hook=gamedev._unique_keys)
        hidden = [f"{label}: control or invisible character in {ascii(text)[:80]}"
                  for text in _hidden(value)]
    except (ValueError, RecursionError) as error:
        raise DataError([f"{label}: cannot read as JSON: {error}"]) from None
    if hidden:
        raise DataError(hidden)
    if not isinstance(value, dict):
        raise DataError([f"{label}: top level must be a JSON object"])
    return value


def _snapshot(data_dir):
    """Return {relative name: bytes} for every data file."""
    paths = [data_dir / "games.json", data_dir / "graph.json",
             *sorted((data_dir / "terms").glob("*.json"))]
    return {path.relative_to(data_dir).as_posix(): path.read_bytes() for path in paths}


def _data_digest(files):
    digests = {name: _sha256(raw) for name, raw in files.items()}
    return _sha256(json.dumps(digests, sort_keys=True).encode())


def _load_files(files):
    """Run the normal loaders on a temporary copy. Return (terms, games)."""
    with tempfile.TemporaryDirectory() as folder:
        root = Path(folder)
        (root / "terms").mkdir()
        for name, raw in files.items():
            (root / name).write_bytes(raw)
        terms, games = gamedev.load(root)
        gamedev.load_graph(root, terms)
        return terms, games


# --- Validation -------------------------------------------------------------


def _known(value, allowed, where, problems):
    """Report unknown keys. Return whether value is an object."""
    if not isinstance(value, dict):
        problems.append(f"{where}: must be a JSON object")
        return False
    problems += [f"{where}: unknown key {key!r}" for key in value if key not in allowed]
    return True


def _check_shape(proposal):
    """Check what the normal loaders do not: exact keys, completeness and evidence."""
    problems = []
    _known(proposal, (*SECTIONS, "extend"), "proposal", problems)
    for key, kind in {**SECTIONS, "extend": dict}.items():
        if key not in proposal:
            if key != "extend":
                problems.append(f"proposal: missing {key!r}")
        elif not isinstance(proposal[key], kind) or kind is str and not proposal[key].strip():
            problems.append(f"proposal: {key!r} must be {KINDS[kind]}")
    if problems:
        raise DataError(problems)

    games, terms, nodes = proposal["games"], proposal["terms"], proposal["nodes"]
    extend = proposal.get("extend", {})
    if not (games or terms or nodes or extend):
        problems.append("proposal: adds nothing")

    for game_id, game in games.items():
        _known(game, GAME_KEYS, f"games: {game_id}", problems)
    for number, term in enumerate(terms, 1):
        where = f"terms: entry {number}"
        if not _known(term, TERM_KEYS, where, problems):
            continue
        gamedev._check_term(term, where, problems)
        if term.get("examples") == []:
            problems.append(f"{where}: 'examples' needs at least one entry")
        plan = term.get("plan")
        if "plan" in term and _known(plan, PLAN_KEYS, f"{where}: plan", problems):
            cases = plan.get("cases")
            for case in cases if isinstance(cases, list) else ():
                _known(case, ("when", "then"), f"{where}: plan case", problems)
    for term_id, node in nodes.items():
        where = f"nodes: {term_id}"
        if not _known(node, NODE_KEYS, where, problems):
            continue
        gamedev._check_list(node, "techniques", 1, where, problems)
        links = node.get("links")
        if not isinstance(links, list) or not links:
            problems.append(f"{where}: 'links' needs at least one link")
            continue
        for link in links:
            _known(link, ("type", "target", "why"), f"{where}: link", problems)
    for term_id, additions in extend.items():
        where = f"extend: {term_id}"
        if _known(additions, EXTEND_KEYS, where, problems):
            for field in additions:
                if field in EXTEND_KEYS:
                    gamedev._check_list(additions, field, 0, where, problems)
            if not any(additions.values()):
                problems.append(f"{where}: adds nothing")

    seen = set()
    for number, item in enumerate(proposal["evidence"], 1):
        where = f"evidence: entry {number}"
        if not _known(item, ("url", "supports"), where, problems):
            continue
        before = len(problems)
        gamedev._check_text(item, ("url", "supports"), where, problems)
        if len(problems) == before:
            if not gamedev._is_https(item["url"]):
                problems.append(f"{where}: 'url' must be a valid https:// address")
            if (item["url"], item["supports"]) in seen:
                problems.append(f"{where}: repeats an earlier entry")
            seen.add((item["url"], item["supports"]))
    if problems:
        raise DataError(problems)


def _dump(value, like):
    """Serialize in the repository's JSON style, keeping the line endings of `like`."""
    raw = (json.dumps(value, indent=2, ensure_ascii=False) + "\n").encode("utf-8")
    return raw.replace(b"\n", b"\r\n") if 2 * like.count(b"\r\n") > like.count(b"\n") else raw


def _merge(files, proposal):
    """Return only the files that change, in an order that stays loadable at every step."""
    problems = []
    parsed = {name: json.loads(raw.decode("utf-8-sig")) for name, raw in files.items()}
    games, graph = parsed["games.json"], parsed["graph.json"]
    changed = set()
    owners = {term["id"]: (name, term) for name, records in parsed.items()
              if name.startswith("terms/") for term in records}

    for game_id, game in proposal["games"].items():
        if game_id in games:
            problems.append(f"games: {game_id} already exists and cannot be replaced")
        games[game_id] = game
        changed.add("games.json")

    new_ids = {term["id"] for term in proposal["terms"] if gamedev._is_text(term.get("id"))}
    problems += [f"terms: {key} already exists, use 'extend'" for key in sorted(new_ids & set(owners))]
    problems += [f"nodes: {key} is not a new term in this proposal"
                 for key in proposal["nodes"] if key not in new_ids]
    problems += [f"nodes: missing an entry for new term {key}"
                 for key in sorted(new_ids - set(proposal["nodes"]))]
    if proposal["terms"]:
        parsed.setdefault(NEW_TERMS, []).extend(proposal["terms"])
        graph["nodes"].update(proposal["nodes"])
        changed |= {NEW_TERMS, "graph.json"}

    for term_id, additions in proposal.get("extend", {}).items():
        if term_id not in owners:
            problems.append(f"extend: {term_id} is not an existing term")
            continue
        name, term = owners[term_id]
        same = {"phrases": gamedev._phrase_key, "aliases": gamedev._joined, "examples": str}
        for field, values in additions.items():
            present = gamedev._names(term) if field == "aliases" else term[field]
            present = set(map(same[field], present))
            problems += [f"extend: {term_id}: {field} already has {value!r}"
                         for value in values if same[field](value) in present]
        for field, values in additions.items():
            term[field].extend(values)
        changed.add(name)

    if problems:
        raise DataError(problems)
    order = sorted(changed, key=lambda name: (name != "games.json", name == "graph.json", name))
    return {name: _dump(parsed[name], files.get(name, files["games.json"])) for name in order}


def _check_support(proposal, terms, games):
    """Every new game must be linked, and every addition must have matching evidence."""
    problems = []
    linked = {game_id for term in terms for game_id in term["examples"]}
    urls = {item["url"] for item in proposal["evidence"]}
    for game_id in proposal["games"]:
        if game_id not in linked:
            problems.append(f"games: {game_id} is not an example of any term")
        if games[game_id]["url"] not in urls:
            problems.append(f"evidence: no entry has the source url of game {game_id}")
    named = set().union(*(gamedev._runs(item["supports"]) for item in proposal["evidence"]))
    touched = {term["id"] for term in proposal["terms"]} | set(proposal.get("extend", {}))
    for term in terms:
        if term["id"] in touched and named.isdisjoint(map(gamedev._joined, gamedev._names(term))):
            problems.append(f"evidence: no 'supports' text names the term {term['term']!r}")
    return problems


def _lookups(terms, games):
    """Yield (query, kind, id) for every name and phrase that should lead to one record."""
    for term in terms:
        for query in (*gamedev._names(term), *term["phrases"]):
            yield query, "term", term["id"]
    for game_id, game in games.items():
        for name in gamedev._game_names(game_id, game):
            yield name, "game", game_id


def _finds(lookup, index, resolved):
    query, kind, key = lookup
    if query not in resolved:
        found = index.resolve(query)
        resolved[query] = (found["game"], found["term"]["id"] if found["term"] else None)
    game, term = resolved[query]
    if kind == "game":
        return game == key
    return term == key


def _check_lookups(old, new):
    """New names and phrases must find their record, and existing ones must still do so."""
    problems = []
    existing = set(_lookups(*old))
    before = gamedev.LookupIndex(*old)
    after = gamedev.LookupIndex(*new)
    previous, current = {}, {}
    for lookup in _lookups(*new):
        query, kind, key = lookup
        if lookup in existing:
            if not _finds(lookup, after, current) and _finds(lookup, before, previous):
                problems.append(f"lookup: {query!r} would no longer find {kind} {key}")
            continue
        works = _finds(lookup, after, current)
        if works and kind == "term":
            works = [term["id"] for _, term in after.search(query, 1)] == [key]
        if not works:
            problems.append(f"lookup: {query!r} does not lead to {kind} {key}")
    return problems


def _validate(raw, files):
    """Return (proposal, changed files), or raise DataError. Writes only to a temp folder."""
    proposal = _parse(raw, "proposal")
    _check_shape(proposal)
    old = _load_files(files)
    changes = _merge(files, proposal)
    new = _load_files({**files, **changes})
    problems = _check_support(proposal, *new) + _check_lookups(old, new)
    if problems:
        raise DataError(problems)
    return proposal, changes


# --- Review record ----------------------------------------------------------


def _review_path(path):
    return path.with_name(path.name + ".review.json")


def _read_review(path):
    """Return the recorded review, None if there is none, or raise DataError."""
    path = _review_path(path)
    if not path.exists() and not path.is_symlink():
        return None
    review = _parse(_read_local(path), path.name)
    if (set(review) != set(REVIEW_KEYS) or not all(map(gamedev._is_text, review.values()))
            or review["verdict"] not in ("approve", "reject")):
        raise DataError([f"{path.name}: not a valid review record"])
    return review


def _is_current(review, raw, files):
    return review["proposal_sha256"] == _sha256(raw) and (
        review["verdict"] == "reject" or review["data_sha256"] == _data_digest(files)
    )


def _check_rejected_copy(path, raw):
    """A different filename in this queue must not bypass a recorded rejection."""
    digest = _sha256(raw)
    for other in path.parent.glob("*.review.json"):
        if other == _review_path(path):
            continue
        content = _read_local(other)
        try:
            record = _parse(content, other.name)
        except DataError:
            continue  # Unrelated malformed sidecars are reported by the brief.
        if record.get("proposal_sha256") == digest and record.get("verdict") == "reject":
            raise DataError(["an identical proposal in this queue was rejected. Revise the draft."])


# --- Writing ----------------------------------------------------------------


class RestoreError(DataError):
    """Some original files could not be put back."""


def _write_new(path, raw):
    """Create a file that must not exist yet."""
    file = open(path, "xb")
    try:
        with file:
            file.write(raw)
            file.flush()
            os.fsync(file.fileno())
    except BaseException:
        path.unlink(missing_ok=True)
        raise


def _staged(path):
    return path.with_name(path.name + ".proposal.tmp")


def _replace(target):
    """A Windows reader can briefly block replacement. Preserve intervening edits."""
    before = target.stat() if target.exists() else None
    for delay in (0.02, 0.05, 0.1, None):
        try:
            os.replace(_staged(target), target)
            return
        except PermissionError as error:
            if delay is None or getattr(error, "winerror", None) not in (5, 32, 33):
                raise
            time.sleep(delay)
            if (target.stat() if target.exists() else None) != before:
                raise OSError(f"{target} changed during a replacement retry") from error


@contextlib.contextmanager
def _locked(directory, name=LOCK):
    path = directory / name
    try:
        _write_new(path, b"")
    except FileExistsError:
        action = "apply" if name == LOCK else "review or apply"
        raise DataError([f"{path} exists: another {action} is running or one was interrupted. "
                         "If none is running, inspect the files before deleting the lock."]) from None
    try:
        yield
    except RestoreError:
        raise  # Keep the lock so nothing else is applied on top of damaged data.
    except BaseException:
        path.unlink()
        raise
    else:
        path.unlink()


def _restore(data_dir, before, changes, started):
    """Undo our own writes, leaving any file that somebody else has changed since."""
    failed = []
    for name in reversed(started):
        path = data_dir / name
        try:
            current = path.read_bytes() if path.exists() else None
            if current == before.get(name):
                continue
            if current != changes[name]:
                raise OSError("it was changed by something else")
            if name in before:
                _staged(path).unlink(missing_ok=True)
                _write_new(_staged(path), before[name])
                _replace(path)
            else:
                path.unlink()
        except OSError as error:
            failed.append(f"could not restore {path}: {error}. Compare it with version control.")
    if failed:
        raise RestoreError(failed)


def _commit(data_dir, before, changes):
    """Write every change, or put back the original files and raise."""
    staged, started = [], []
    try:
        for name, raw in changes.items():
            path = _staged(data_dir / name)
            _write_new(path, raw)
            staged.append(path)
        if _snapshot(data_dir) != before:
            raise DataError(["data/ changed while applying, nothing was written"])
        for name in changes:
            target = data_dir / name
            if (target.read_bytes() if target.exists() else None) != before.get(name):
                raise DataError([f"{name} changed while applying, keeping the outside edit"])
            started.append(name)
            _replace(target)
        if _snapshot(data_dir) != {**before, **changes}:
            raise DataError(["data/ changed while applying, so this proposal was undone"])
    except BaseException:
        _restore(data_dir, before, changes, started)
        raise
    finally:
        for path in staged:
            with contextlib.suppress(OSError):
                path.unlink(missing_ok=True)


# --- Commands ---------------------------------------------------------------


def _print_proposal(proposal, changes):
    print(f"Summary: {proposal['summary']}")
    for game_id, game in proposal["games"].items():
        print(f"New game: {game['title']} ({game_id})")
    for term in proposal["terms"]:
        print(f"New term: {term['term']} ({term['id']})")
    for term_id, additions in proposal.get("extend", {}).items():
        for field, values in additions.items():
            if values:
                print(f"Extend {term_id} {field}: {'; '.join(values)}")
    for item in proposal["evidence"]:
        print(f"Evidence: {item['url']}\n  {item['supports']}")
    print(f"Files: {', '.join(changes)}")


def command_check(args, raw, data_dir):
    files = _snapshot(data_dir)
    print(f"Catalog SHA-256: {_data_digest(files)}")
    proposal, changes = _validate(raw, files)
    _print_proposal(proposal, changes)
    review = _read_review(args.file)
    if review is None:
        print("Review: none yet")
    else:
        state = "current" if _is_current(review, raw, files) else "STALE, review again"
        print(f"Review: {review['verdict']} ({state}), {review['reviewed_at']}\n  {review['note']}")
    print("OK: the proposal is valid. Nothing was changed.")


def command_review(args, raw, data_dir):
    files = _snapshot(data_dir)
    if (args.expect_proposal, args.expect_data) not in (
            (None, None), (_sha256(raw), _data_digest(files))):
        raise DataError(["supply both matching reviewer digests. Recheck the proposal and catalog."])
    earlier = _read_review(args.file)
    if earlier and _is_current(earlier, raw, files):
        raise DataError([f"this exact proposal already has a review: {earlier['verdict']}. "
                         "Revise the proposal to have it reviewed again."])
    if args.verdict == "approve":
        _check_rejected_copy(args.file, raw)
        _validate(raw, files)
    review = dict(zip(REVIEW_KEYS, (
        _sha256(raw), _data_digest(files), args.verdict, args.note,
        datetime.now(timezone.utc).isoformat(timespec="seconds"),
    )))
    path = _review_path(args.file)
    _write_new(_staged(path), _dump(review, b""))
    try:
        if _read_local(args.file) != raw or _snapshot(data_dir) != files:
            raise DataError(["proposal or catalog changed during review. Recheck both."])
        _replace(path)
    finally:
        _staged(path).unlink(missing_ok=True)
    print(f"Recorded {args.verdict} in {path}. data/ was not changed.")


def command_apply(args, raw, data_dir):
    if args.approve != _sha256(raw):
        raise DataError(["--approve does not match this file. Check it again before approving."])
    with _locked(data_dir):
        files = _snapshot(data_dir)
        review = _read_review(args.file)
        if review is None:
            raise DataError(["no review is recorded for this proposal"])
        if not _is_current(review, raw, files):
            raise DataError(["the proposal or data/ changed after the review, so review it again"])
        if review["verdict"] != "approve":
            raise DataError([f"the review rejected this proposal: {review['note']}"])
        _check_rejected_copy(args.file, raw)
        proposal, changes = _validate(raw, files)
        if _read_local(args.file) != raw or _read_review(args.file) != review:
            raise DataError(["the proposal or verdict changed during validation. Recheck both."])
        _check_rejected_copy(args.file, raw)
        _commit(data_dir, files, changes)
    _print_proposal(proposal, changes)
    print("Applied to local files only. Run the tests and inspect the diff before committing.")


def _digest(text):
    if not re.fullmatch(r"[0-9a-fA-F]{64}", text):
        raise argparse.ArgumentTypeError("must be the full 64-character SHA-256")
    return text.lower()


def _note(text):
    if not text.strip() or not text.isprintable():
        raise argparse.ArgumentTypeError("must be one non-empty line of text")
    return text


def build_parser():
    parser = argparse.ArgumentParser(
        prog="proposals.py", description="Check, review and apply proposed vocabulary additions."
    )
    commands = parser.add_subparsers(dest="command", required=True)
    check = commands.add_parser("check", help="validate a proposal without changing anything")
    check.set_defaults(run=command_check)
    review = commands.add_parser("review", help="record an independent review beside the proposal")
    review.add_argument("--verdict", choices=("approve", "reject"), required=True)
    review.add_argument("--expect-proposal", type=_digest, help="proposal SHA-256 checked by the reviewer")
    review.add_argument("--expect-data", type=_digest, help="catalog SHA-256 checked by the reviewer")
    review.add_argument("--note", type=_note, required=True, help="what was verified, and where")
    review.set_defaults(run=command_review)
    apply = commands.add_parser("apply", help="write a reviewed proposal that a person approved")
    apply.add_argument("--approve", type=_digest, metavar="SHA256", required=True,
                       help="digest of the exact file being approved, as printed by check")
    apply.set_defaults(run=command_apply)
    for command in (check, review, apply):
        command.add_argument("file", type=Path, metavar="FILE", help="proposal JSON file")
    return parser


def main(argv=None, data_dir=gamedev.DATA_DIR):
    args = build_parser().parse_args(argv)
    data_dir = Path(data_dir)
    try:
        if args.file.resolve().is_relative_to(data_dir.resolve()):
            raise DataError(["keep proposals outside data/"])
        if args.file.parent.resolve() != args.file.parent.absolute():
            raise DataError(["use a direct path to the proposal folder"])
        # Serialize decisions in this queue from the initial read through replacement.
        # Scheduled reviewers only need permission to write inside the proposal folder.
        lock = contextlib.nullcontext() if args.command == "check" else _locked(args.file.parent, ".reviews.lock")
        with lock:
            raw = _read_local(args.file)
            print(f"SHA-256: {_sha256(raw)}")
            args.run(args, raw, data_dir)
    except (DataError, OSError, RuntimeError) as error:
        for problem in getattr(error, "problems", [str(error)]):
            print(f"error: {problem}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    # Piped output on Windows otherwise uses a legacy code page and can crash.
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8")
    sys.exit(main())
