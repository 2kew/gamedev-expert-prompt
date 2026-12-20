"""Mask four saved two-turn runs and decode independent offline grades."""
import argparse
import json
from pathlib import Path
import secrets
from statistics import mean
import sys

import agent_benchmark as io


TASKS = Path(__file__).resolve().parent / "research" / "mentor-tasks.json"
ARMS = ("plain", "skill", "catalog", "combined")
LABELS = "ABCD"
TURNS = ("first", "followup")
METRICS = ("intent", "teaching", "demonstration", "precision", "interactions",
           "follow_through", "validation")


def tasks():
    rows = io._index(io._read(TASKS), "tasks")
    if len(rows) != 6:
        raise ValueError("Expected the six mentor v1 tasks")
    for task, row in rows.items():
        io._fields(row, ("id", *TURNS, "checks"), task)
        if (not all(io._text(row[k]) for k in TURNS) or not isinstance(row["checks"], list)
                or not row["checks"] or not all(map(io._text, row["checks"]))):
            raise ValueError(f"{task}: expected two prompts and grader checks")
    return rows


def _complete(answer, where):
    io._fields(answer, TURNS, where)
    if not all(isinstance(v, str) for v in answer.values()):
        raise ValueError(f"{where}: expected string replies")
    return all(map(io._text, answer.values()))


def prepare(runs):
    roster = tasks()
    io._fields(runs, ARMS, "runs")
    answers = {arm: io._index(rows, arm, roster) for arm, rows in runs.items()}
    packet, sides = [], {}
    shuffle = secrets.SystemRandom().shuffle
    for task, prompts in roster.items():
        order = list(ARMS)
        shuffle(order)
        sides[task] = dict(zip(LABELS, order))
        masked = {}
        for label, arm in sides[task].items():
            row = answers[arm].get(task, dict(id=task, first="", followup=""))
            io._fields(row, ("id", *TURNS), f"{arm} {task}")
            masked[label] = {k: row[k] for k in TURNS}
            _complete(masked[label], f"{arm} {task}")
        packet.append(dict(prompts, answers=masked))
    key = dict(nonce=secrets.token_hex(32), sides=sides)
    return dict(packet_id=io._packet_id(packet, key), tasks=packet), key


def _ratings(grades):
    if not isinstance(grades, list):
        raise ValueError("Expected a ratings array")
    result = {}
    for row in grades:
        io._fields(row, ("id", "label", *METRICS, "reason"), "rating")
        pair = row["id"], row["label"]
        if not all(map(io._text, pair)) or pair in result or not io._text(row["reason"]):
            raise ValueError("Expected a unique task and label with a reason")
        if any(type(row[k]) is not int or not 0 <= row[k] <= 2 for k in METRICS):
            raise ValueError(f"{pair}: each mark must be an integer from 0 to 2")
        result[pair] = dict(row, total=sum(row[k] for k in METRICS))
    return result


def score(packet, key, grades):
    io._fields(packet, ("packet_id", "tasks"), "packet")
    io._fields(key, ("nonce", "sides"), "key")
    io._fields(grades, ("packet_id", "ratings"), "grades")
    if packet["packet_id"] != io._packet_id(packet["tasks"], key) or grades["packet_id"] != packet["packet_id"]:
        raise ValueError("Packet, key and grades do not match")
    roster = tasks()
    io._fields(key["sides"], roster, "assignments")
    rows = io._index(packet["tasks"], "packet", roster)
    if rows.keys() != roster.keys() or not io._text(key["nonce"]):
        raise ValueError("Invalid task roster or key")
    ratings = _ratings(grades["ratings"])
    results, paired = [], []
    failures = {arm: [] for arm in ARMS}
    wins = dict.fromkeys(ARMS, 0)
    ties = 0
    for task, row in rows.items():
        order = key["sides"][task]
        io._fields(order, LABELS, task)
        if not all(arm in order.values() for arm in ARMS):
            raise ValueError(f"{task}: invalid assignment")
        if {k: v for k, v in row.items() if k != "answers"} != roster[task]:
            raise ValueError(f"{task}: prompts differ from mentor v1")
        io._fields(row.get("answers"), LABELS, task)
        marks = {}
        for label, arm in order.items():
            if not _complete(row["answers"][label], task):
                failures[arm].append(task)
                continue
            if (task, label) not in ratings:
                raise ValueError(f"{task} {label}: missing grade")
            marks[arm] = ratings.pop((task, label))
        leaders = []
        if len(marks) == len(ARMS):
            paired.append(marks)
            top = max(m["total"] for m in marks.values())
            leaders = [arm for arm in ARMS if marks[arm]["total"] == top]
            if len(leaders) == 1:
                wins[leaders[0]] += 1
            else:
                ties += 1
        results.append(dict(id=task, grades=marks, leaders=leaders))
    if ratings:
        raise ValueError("Unexpected grade for an unknown or incomplete answer")
    means = {arm: {k: mean(r[arm][k] for r in paired) if paired else None
                   for k in (*METRICS, "total")} for arm in ARMS}
    return dict(packet_id=packet["packet_id"], failures=failures, paired=len(paired),
                wins=wins, ties=ties, means=means, results=results)


def _packet(path):
    # tasks[].answers.A adds one container beyond the older pair format.
    with path.open("rb") as stream:
        raw = stream.read(io.MAX_FILE_BYTES + 1)
    if len(raw) > io.MAX_FILE_BYTES:
        raise ValueError("Packet exceeds size limit")
    data = json.loads(raw.decode("utf-8-sig"), object_pairs_hook=io._object)
    io._check_depth(data, remaining=5)
    return data


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    for command, names in (("prepare", ["runs"]), ("score", ["grades", "report"])):
        sub = commands.add_parser(command, allow_abbrev=False)
        for name in ["packet", "key", *names]:
            sub.add_argument("--" + name, type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        if args.command == "prepare":
            packet, key = prepare({arm: io._read(args.runs / f"{arm}.json") for arm in ARMS})
            outputs = ((args.key, io._encode(key)), (args.packet, io._encode(packet)))
            if any(len(payload) > io.MAX_FILE_BYTES for _, payload in outputs):
                raise ValueError("Output exceeds size limit for scoring")
            io._write_files(*outputs)
        else:
            report = score(_packet(args.packet), io._read(args.key), io._read(args.grades))
            io._write_files((args.report, io._encode(report)))
    except (OSError, ValueError, RecursionError, OverflowError) as exc:
        print(f"mentor_benchmark: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
