#!/usr/bin/env python3
"""Offline design comparisons and proposed experiments. See docs/atlas.md."""

import argparse
import json
import sys
from collections import Counter, deque
from copy import deepcopy
from graphlib import CycleError, TopologicalSorter
from pathlib import Path

import gamedev
import vocabulary


RULES = Path(__file__).resolve().parent / "research" / "atlas.json"
INVERSE = {"requires": "required_by", "exception": "exception_to",
           "alternative": "alternative", "interacts": "interacts", "compare": "compared_by"}


def _rules(path):
    problems = []
    data = gamedev._read_json(path, "atlas.json", dict, problems)
    for key, kind in (("profiles", dict), ("experiments", dict), ("variants", dict), ("links", list)):
        if not isinstance(data.get(key), kind):
            problems.append(f"atlas.json: expected {key} to be a {kind.__name__}")
    if problems:
        raise gamedev.DataError(problems)
    for name, pair in data["variants"].items():
        if (not isinstance(pair, list) or len(pair) != 2 or not all(map(gamedev._is_text, pair))
                or gamedev._repeated(pair) or name in data["experiments"]):
            problems.append(f"atlas.json: variants: {name}: expected two distinct options "
                            "outside a dedicated experiment")
    for section in ("profiles", "experiments"):
        for name, item in data[section].items():
            where = f"atlas.json: {section}: {name}"
            if not isinstance(item, dict):
                problems.append(f"{where}: expected an object")
                continue
            gamedev._check_text(item, ("setup", "fixed", "test", "pitfall", "question"),
                                where, problems)
            gamedev._check_list(item, "knobs", 1, where, problems)
            if section == "experiments":
                gamedev._check_list(item, "options", 2, where, problems)
                gamedev._check_list(item, "steps", 1, where, problems)
    seen = set()
    for i, link in enumerate(data["links"]):
        where = f"atlas.json: link {i}"
        if not isinstance(link, dict):
            problems.append(f"{where}: expected an object")
            continue
        gamedev._check_text(link, ("source", "type", "target", "why"), where, problems)
        pair = (link.get("source"), link.get("target"))
        if not all(map(gamedev._is_text, pair)):
            continue
        if pair in seen or pair[0] == pair[1] or link.get("type") not in tuple(gamedev.LINK_TYPES):
            problems.append(f"{where}: duplicate, self or unknown link type")
        seen.add(pair)
    if problems:
        raise gamedev.DataError(problems)
    return data


def _unique(items):
    return list(dict.fromkeys(s for s in items if s))


def _proposal(row, rules):
    detail = rules["experiments"].get(row["term"])
    profile = detail or rules["profiles"].get(row.get("topic"))
    note = row.get("note") or {}
    changes = _unique([row.get("implementation"), note.get("try")])
    tests = _unique([row.get("check"), note.get("check")])
    if not (profile and changes and tests):
        return {"kind": "fallback", "steps": changes, "tests": tests,
                "question": "Which observable result should change, and what should stay the same?",
                "options": [], "knobs": [], "fixed": "", "pitfalls": [],
                "missing": [label for label, value in (("topic profile", profile),
                            ("implementation", changes), ("check", tests)) if not value]}
    pair = rules["variants"].get(row["term"])
    options = profile.get("options") or pair or [
        f"Keep the current behavior and record the baseline. {tests[0]}",
        changes[0],
    ]
    if pair:
        # A topic can span very different observables (e.g. footsteps vs braking).
        # Measure the authored check against each variant, not the topic's default.
        fixed = "initial state, input sequence and random seed where applicable"
        return {"kind": "detailed", "question": f"Which fits better, {pair[0]} or {pair[1]}?",
                "options": pair, "knobs": pair, "fixed": fixed,
                "steps": [*changes, f"Run A with {pair[0]}. Record the result of the check.",
                          f"Restore the starting state and run B with {pair[1]}. Compare both results."],
                "tests": _unique(tests + [f"Switch back to {pair[0]} and verify the original A result returns."]),
                "pitfalls": ["Reset any state left by the first trial before testing the other option."]}
    if not detail:
        return {"kind": "topic", "question": row.get("request") or profile["question"],
                "options": options, "knobs": ["baseline", row["term"]],
                "fixed": "starting state, inputs and test conditions",
                "steps": [options[0], *changes, "Repeat the check with the change enabled."],
                "pitfalls": ["Changing another rule between runs can hide the effect of this change."],
                "tests": _unique(tests + ["Restore the baseline and confirm the change is reversible."])}
    steps = [profile["setup"], *profile.get("steps", changes)]
    return {"kind": "experiment",
            "question": profile["question"],
            "options": options, "steps": steps, "fixed": profile["fixed"],
            "knobs": profile["knobs"], "pitfalls": [profile["pitfall"]],
            "tests": _unique(tests + [profile["test"]])}


def _mechanic_plan(term, node):
    plan = dict(term.get("plan") or {})
    plan.update(kind="worked" if plan else "mechanic",
                tests=_unique([*plan.get("tests", []), *node.get("tests", [])]),
                pitfalls=_unique([term.get("tradeoff"), *plan.get("interrupts", [])]))
    plan.setdefault("steps", _unique([term.get("implementation")]))
    return plan


class Atlas:
    """Names are the public keys. Mechanics IDs and unambiguous aliases also resolve."""

    def __init__(self, records, aliases, omitted):
        self._records = records
        self.terms = tuple(records)
        self.omitted = sorted(omitted)
        self._names = {}
        for alias, name in aliases:
            key = gamedev._joined(alias)
            if self._names.setdefault(key, name) != name:
                self._names[key] = None

    def _resolve(self, name):
        return name if name in self._records else self._names.get(gamedev._joined(name))

    def describe(self, term):
        return deepcopy(self._records.get(self._resolve(term)))

    def path(self, start, end):
        """Shortest design path, including labeled inverse links. Unknown/unreachable -> None."""
        start, end = self._resolve(start), self._resolve(end)
        if not start or not end:
            return None
        queue = deque([start])
        previous = {start: None}
        while queue:
            current = queue.popleft()
            if current == end:
                result = []
                while current != start:
                    edge = previous[current]
                    result.append(dict(edge))
                    current = edge["source"]
                return result[::-1]
            for edge in self._records[current]["links"]:
                target = edge["target"]
                if target not in previous:
                    previous[target] = edge
                    queue.append(target)
        return None

    def stats(self):
        records = list(self._records.values())
        plans = [r["plan"] for r in records]
        trials = [r.get("trial", r["plan"]) for r in records if "topic" in r]
        links = [link for r in records for link in r["links"]]
        return {"terms": len(records), "glossary": sum("topic" in r for r in records),
                "mechanics": sum("id" in r for r in records),
                "plans": dict(Counter(p["kind"] for p in plans)),
                "glossary_trials": dict(Counter(t["kind"] for t in trials)),
                "distinct_authored_pairs": len({tuple(p["options"]) for p in trials
                                                if p["kind"] in ("experiment", "detailed")}),
                "distinct_steps_and_tests": len({(tuple(p["steps"]), tuple(p["tests"]))
                                                for p in plans if p["steps"] and p["tests"]}),
                "links": dict(Counter(e["type"] for e in links)),
                "without_links": [r["term"] for r in records if not r["links"]],
                "omitted_rule_names": self.omitted}


def build(rows, terms, graph, *, games=None, rules_path=RULES):
    """Join loaded catalogs. Partial catalogs omit absent endpoints and keep usable plans."""
    rules = _rules(rules_path)
    records, aliases = {}, []
    nodes = (graph or {}).get("nodes", {})
    ids = {t["id"]: t["term"] for t in terms}
    for row in rows:
        name = row["term"]
        records[name] = {**row, "topic": row.get("topic"), "links": [],
                         "plan": _proposal(row, rules)}
        aliases.extend((a, name) for a in (row.get("note") or {}).get("aliases", []))
    for term in terms:
        name, key = term["term"], term["id"]
        node = nodes.get(key, {})
        # A promotion keeps the glossary evidence separate from mechanic game IDs.
        if name in records:
            records[name]["trial"] = records[name]["plan"]
        records[name] = {**records.get(name, {}), "term": name, "id": key,
                         "definition": term.get("definition"), "intent": node.get("intent"),
                         "game_ids": term.get("examples", []), "techniques": node.get("techniques", []),
                         "links": [], "plan": _mechanic_plan(term, node)}
        if games is not None and not records[name].get("examples"):
            records[name]["examples"] = [
                {"game": game["title"], **{k: game[k] for k in
                 ("url", "locator", "kind", "observation", "reviewed") if k in game}}
                for game in gamedev._examples(term, games)
            ]
        aliases.extend((a, name) for a in [key, *term.get("aliases", [])])
    aliases.extend((name, name) for name in records)
    omitted = (set(rules["experiments"]) | set(rules["variants"])).difference(records)
    pairs, relations = set(), set()
    prerequisites = TopologicalSorter()

    def add(a, kind, b, why, origin, reverse=False):
        if a not in records or b not in records or a == b:
            return
        # A published node may state several different relations to the same mechanic.
        if (a, kind, b) in relations:
            return
        if (a, b) in pairs and (kind in {"compare", "compared_by"} or (origin == "atlas" and not reverse)):
            return
        pairs.add((a, b))
        relations.add((a, kind, b))
        if kind == "requires":
            prerequisites.add(a, b)
        records[a]["links"].append({"source": a, "type": kind, "target": b, "why": why,
                                    "origin": origin, "reverse": reverse})

    for key, name in ids.items():
        for link in nodes.get(key, {}).get("links", []):
            add(name, link["type"], ids.get(link["target"]), link["why"], "mechanic")
    for link in rules["links"]:
        a, b = link["source"], link["target"]
        omitted.update(n for n in (a, b) if n not in records)
        add(a, link["type"], b, link["why"], "atlas")
    try:
        prerequisites.prepare()
    except CycleError as error:
        raise gamedev.DataError([f"atlas.json: prerequisite cycle {error.args[1]}"]) from None

    explicit = [edge for r in records.values() for edge in r["links"]]
    for edge in explicit:
        add(edge["target"], INVERSE[edge["type"]], edge["source"],
            edge["why"], edge["origin"], True)

    def compare(name, other, origin):
        if other in records:
            target = records[other]
            why = (target.get("note") or {}).get("definition") or target.get("definition")
            if why or target.get("request"):
                add(name, "compare", other, why or target["request"], origin)

    for row in rows:
        for other in (row.get("note") or {}).get("compare", []):
            compare(row["term"], other, "note")
        compare(row["term"], row.get("related"), "glossary")
    for term in terms:
        for key in term.get("related", []):
            compare(term["term"], ids.get(key), "related")
    for r in records.values():
        for edge in list(r["links"]):
            if edge["type"] == "compare":
                compare_reason = r.get("definition") or r.get("request")
                if compare_reason:
                    add(edge["target"], "compared_by", r["term"], compare_reason,
                        edge["origin"], True)
    return Atlas(records, aliases, omitted)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("check")
    commands.add_parser("show").add_argument("term")
    path = commands.add_parser("path")
    path.add_argument("start")
    path.add_argument("end")
    args = parser.parse_args(argv)
    try:
        terms, games = gamedev.load(gamedev.DATA_DIR)
        atlas = build(vocabulary.load(), terms, gamedev.load_graph(gamedev.DATA_DIR, terms), games=games)
    except gamedev.DataError as error:
        print(error, file=sys.stderr)
        return 1
    if args.command == "check":
        result = atlas.stats()
    elif args.command == "show":
        result = atlas.describe(args.term)
    else:
        result = atlas.path(args.start, args.end)
    print(json.dumps(result, indent=2))
    return int(result is None or (args.command == "check" and bool(atlas.omitted)))


if __name__ == "__main__":
    sys.exit(main())
