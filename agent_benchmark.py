"""Prepare blind agent comparisons and summarize independent ratings offline."""
import argparse
import hashlib
import json
import math
import os
from pathlib import Path
import secrets
from statistics import mean
import sys


ARMS = ("baseline", "candidate")
METRICS = ("correctness", "project_fit", "teaching", "discovery", "evidence",
           "demonstration", "regressions")
MEASUREMENTS = ("elapsed_s", "tokens", "cost")
MAX_FILE_BYTES = 8 * 1024 * 1024


def _object(items):
    result = {}
    for key, value in items:
        if key in result:
            raise ValueError(f"Duplicate JSON field {key!r}")
        result[key] = value
    return result


def _check_depth(value, remaining=4):
    # The deepest valid containers are grades.ratings[].A and key.stats.<arm>.<id>.
    if not isinstance(value, (dict, list)):
        return
    if remaining == 0:
        raise ValueError("JSON nested too deeply")
    for child in value.values() if isinstance(value, dict) else value:
        _check_depth(child, remaining - 1)


def _measurement(token):
    value = float(token)
    if value == 0 and token.lower().partition("e")[0].strip("-0."):
        raise ValueError("Measurement underflows to zero")
    return value


def _read(path):
    with path.open("rb") as stream:
        raw = stream.read(MAX_FILE_BYTES + 1)
    if len(raw) > MAX_FILE_BYTES:
        raise ValueError(f"{path}: exceeds {MAX_FILE_BYTES} bytes")
    try:
        data = json.loads(raw.decode("utf-8-sig"), object_pairs_hook=_object, parse_float=_measurement)
        _check_depth(data)
        return data
    except RecursionError as exc:
        raise ValueError(f"{path}: JSON nested too deeply") from exc
    except ValueError as exc:
        raise ValueError(f"{path}: {exc}") from exc


def _encode(data):
    payload = json.dumps(data, indent=2, ensure_ascii=False, allow_nan=False) + "\n"
    return payload.encode("utf-8")


def _write_files(*outputs):
    """Create pre-encoded files exclusively and roll back the group on failure."""
    created = []
    try:
        for path, payload in outputs:
            with path.open("xb") as stream:
                try:
                    identity = os.fstat(stream.fileno())
                except OSError:
                    # Never unlink a path if ownership cannot be verified.
                    print(f"Check the empty output at {path} before retrying.", file=sys.stderr)
                    raise
                created.append((path, identity))
                if stream.write(payload) != len(payload):
                    raise OSError(f"{path}: incomplete write")
    except BaseException:
        for path, original in reversed(created):
            try:
                if os.path.samestat(original, path.lstat()):
                    path.unlink()
            except FileNotFoundError:
                pass
            except OSError as exc:
                print(f"agent_benchmark: could not remove {path}: {exc}", file=sys.stderr)
        raise


def _fields(row, required, where, optional=()):
    if not isinstance(row, dict) or not set(required) <= row.keys() <= set(required).union(optional):
        raise ValueError(f"{where}: expected fields {', '.join(required)}"
                         + (f" and optional {', '.join(optional)}" if optional else ""))


def _text(value):
    return isinstance(value, str) and bool(value.strip())


def _index(rows, where, allowed=None):
    if not isinstance(rows, list):
        raise ValueError(f"{where}: expected an array")
    result = {}
    for row in rows:
        if not isinstance(row, dict) or not _text(row.get("id")):
            raise ValueError(f"{where}: each row needs a nonempty string id")
        task = row["id"]
        if task in result or (allowed is not None and task not in allowed):
            raise ValueError(f"{where}: duplicate or unknown id {task!r}")
        result[task] = row
    return result


def _answers(rows, arm, tasks):
    answers, stats = {}, {}
    for task, row in _index(rows, arm, tasks).items():
        where = f"{arm} {task}"
        _fields(row, ("id", "answer"), where, MEASUREMENTS)
        if not isinstance(row["answer"], str):
            raise ValueError(f"{where}: answer must be a string")
        measures = {k: row[k] for k in MEASUREMENTS if k in row}
        for name, value in measures.items():
            if (type(value) not in (int, float) or value < 0 or not math.isfinite(value)
                    or (name == "tokens" and type(value) is not int)):
                raise ValueError(f"{where}: invalid {name}")
        if row["answer"].strip():
            answers[task] = row["answer"]
            stats[task] = measures
    return answers, stats


def _packet_id(pairs, key):
    # Include a private nonce so even a single pair cannot reveal the assignment by guessing.
    data = json.dumps([pairs, key], sort_keys=True, separators=(",", ":"), allow_nan=False)
    return hashlib.sha256(data.encode("ascii")).hexdigest()


def prepare(tasks, baseline, candidate):
    """Return a grader packet and a separate private key. Inputs are decoded JSON arrays."""
    tasks = _index(tasks, "tasks")
    if not tasks:
        raise ValueError("At least one task is required")
    answers, stats = {}, {}
    for arm, rows in zip(ARMS, (baseline, candidate)):
        answers[arm], stats[arm] = _answers(rows, arm, tasks)
    sides, pairs = {}, []
    for task, row in tasks.items():
        _fields(row, ("id", "query", "fixture"), task)
        if not _text(row["query"]) or not isinstance(row["fixture"], str):
            raise ValueError(f"{task}: expected a nonempty query and a string fixture")
        if task in answers["baseline"] and task in answers["candidate"]:
            a, b = ARMS if secrets.randbelow(2) == 0 else ARMS[::-1]
            sides[task] = "A" if a == "candidate" else "B"
            pairs.append(dict(id=task, query=row["query"], fixture=row["fixture"],
                              A=answers[a][task], B=answers[b][task]))
    key = dict(nonce=secrets.token_hex(32), tasks=list(tasks), candidate_side=sides, stats=stats)
    return dict(packet_id=_packet_id(pairs, key), pairs=pairs), key


def _validate_grade(row):
    task = row["id"]
    _fields(row, ("id", "A", "B", "preference", "reason"), task)
    if row["preference"] not in ("A", "B", "tie") or not _text(row["reason"]):
        raise ValueError(f"{task}: expected preference A, B or tie and a nonempty reason")
    for side in ("A", "B"):
        _fields(row[side], METRICS, f"{task} {side}")
        for name, value in row[side].items():
            if type(value) is not int or not 0 <= value <= 4:
                raise ValueError(f"{task} {side}: {name} must be an integer from 0 to 4")


def _comparison(values):
    """Use exactly the same task IDs on both sides, including measured zeroes."""
    if not values:
        return dict(n=0, baseline=None, candidate=None, delta=None)
    baseline, candidate = map(mean, zip(*values))
    return dict(n=len(values), baseline=baseline, candidate=candidate, delta=candidate - baseline)


def score(packet, key, grades):
    """Check the packet and summarize only submitted, complete paired ratings."""
    _fields(packet, ("packet_id", "pairs"), "packet")
    _fields(key, ("nonce", "tasks", "candidate_side", "stats"), "key")
    _fields(grades, ("packet_id", "ratings"), "grades")
    if packet["packet_id"] != _packet_id(packet["pairs"], key):
        raise ValueError("Packet and key do not match or were changed")
    if grades["packet_id"] != packet["packet_id"]:
        raise ValueError("Grades refer to a different packet")
    pairs = _index(packet["pairs"], "pairs")
    ratings = _index(grades["ratings"], "ratings", pairs)
    stats = key["stats"]
    missing = {arm: [t for t in key["tasks"] if t not in stats[arm]] for arm in ARMS}
    coverage = dict(tasks=len(key["tasks"]), paired=len(pairs), graded=len(ratings),
                    complete=len(ratings) == len(key["tasks"]), missing_answers=missing,
                    missing_grades=[t for t in pairs if t not in ratings])

    preferences = dict(baseline=0, candidate=0, tie=0)
    results = []
    for task in pairs:
        if task not in ratings:
            continue
        row = ratings[task]
        _validate_grade(row)
        candidate = key["candidate_side"][task]
        baseline = "B" if candidate == "A" else "A"
        winner = {baseline: "baseline", candidate: "candidate", "tie": "tie"}[row["preference"]]
        preferences[winner] += 1
        results.append(dict(id=task, candidate_side=candidate, baseline=row[baseline], candidate=row[candidate],
                            preference=winner, reason=row["reason"]))
    metrics = {name: _comparison([(r["baseline"][name], r["candidate"][name]) for r in results])
               for name in METRICS}
    runtime = {}
    for name in MEASUREMENTS:
        measured = [t for t in pairs if all(name in stats[arm][t] for arm in ARMS)]
        summary = _comparison([(stats["baseline"][t][name], stats["candidate"][t][name])
                               for t in measured])
        summary["recorded"] = {arm: sum(name in row for row in stats[arm].values()) for arm in ARMS}
        runtime[name] = summary
    return dict(packet_id=packet["packet_id"], coverage=coverage, preferences=preferences,
                metrics=metrics, runtime=runtime, results=results)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    commands = parser.add_subparsers(dest="command", required=True)
    prep = commands.add_parser("prepare", help="Create a blind packet and private key", allow_abbrev=False)
    for name in ("tasks", "baseline", "candidate", "packet", "key"):
        prep.add_argument("--" + name, type=Path, required=True)
    grade = commands.add_parser("score", help="Decode independent grades", allow_abbrev=False)
    for name in ("packet", "key", "grades"):
        grade.add_argument("--" + name, type=Path, required=True)
    grade.add_argument("--out", type=Path, help="Write a new report file instead of stdout")
    args = parser.parse_args(argv)
    try:
        if args.command == "prepare":
            if args.packet.resolve() == args.key.resolve() or args.packet.exists() or args.key.exists():
                raise ValueError("Use distinct new paths for the packet and private key")
            packet, key = prepare(_read(args.tasks), _read(args.baseline), _read(args.candidate))
            outputs = ((args.key, _encode(key)), (args.packet, _encode(packet)))
            for path, payload in outputs:
                if len(payload) > MAX_FILE_BYTES:
                    raise ValueError(f"{path}: exceeds {MAX_FILE_BYTES} bytes for scoring")
            _write_files(*outputs)
            print(f"Prepared {len(packet['pairs'])} of {len(key['tasks'])} pairs. Share only the packet.")
        else:
            report = score(_read(args.packet), _read(args.key), _read(args.grades))
            payload = _encode(report)
            if args.out:
                _write_files((args.out, payload))
            else:
                print(json.dumps(report, indent=2, allow_nan=False))
    except (OSError, ValueError, OverflowError, RecursionError) as exc:
        print(f"agent_benchmark: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
