"""Run offline retrieval and compound-design evaluations. No player logs or network."""
import argparse
from collections import Counter, defaultdict
import json
from pathlib import Path
import sys

import answer
import gamedev
import profiles
import systems
import vocabulary

ROOT = Path(__file__).resolve().parent

# Written independently of the indexed requests, aliases and design scenarios.
# Only single, positive mechanic questions require standalone resolver confidence.
# Negation, game context and multi-part designs are decisions for the final answer.
ROUTING_CASES = (
    dict(query="Let me jump a moment after running off the ledge.", status="proposal", mechanic="coyote-time"),
    dict(query="Remember my jump input a split second before landing.", status="proposal", mechanic="jump-buffering"),
    dict(query="Add camera collision so my view stays clear of walls.", status="proposal", mechanic="camera-collision"),
    dict(query="Give the controller a little aim assist at close range.", status="proposal", mechanic="aim-assist"),
    dict(query="Let my character do a wall jump when cornered.", status="proposal", mechanic="wall-jump"),
    dict(query="Should I use jump buffering or coyote time?", status="clarify",
         choices=["jump-buffering", "coyote-time"]),
    dict(query="Should my controller have aim assist or lock-on targeting?", status="clarify",
         choices=["aim-assist", "target-lock"]),
    dict(query="Don't add coyote time to my controller.", status="clarify", excluded=["coyote-time"]),
    dict(query="Use jump buffering without coyote time.", status="proposal",
         reviewed=["jump-buffering"], excluded=["coyote-time"]),
    dict(query="Portal 2", status="game", game="Portal 2"),
    dict(query="Describe Hollow Knight: Silksong", status="abstain"),
    dict(query="Describe combat in Sekiro: Shadows Die Twice.", status="profile", appid=814380),
    dict(query="How does Subnautica: Below Zero work?", status="profile", appid=848450),
    dict(query="How does RimWorld play?", status="profile", appid=294100),
    dict(query="How do mouse-only controls work in RimWorld?", status="profile", appid=294100,
         evidence="Mouse-only controls"),
    dict(query="Compare RimWorld and Valheim", status="clarify", games=["RimWorld", "Valheim"]),
    dict(query="RimWorld or Valheim?", status="clarify", games=["RimWorld", "Valheim"]),
    dict(query="Explain jump buffering in Hollow Knight and give me code.", status="proposal",
         appid=367520, reviewed=["jump-buffering"], code=["jump-buffering"]),
    dict(query="How does weather affect scent in RimWorld and Valheim?", status="clarify",
         games=["RimWorld", "Valheim"]),
    dict(query="How do I implement jump buffering and coyote time like in Hollow Knight?",
         status="proposal", appid=367520, reviewed=["jump-buffering", "coyote-time"],
         code=["jump-buffering", "coyote-time"]),
    dict(query="How can I add scent tracking in my game like in RimWorld? Rain washes the scent away.",
         status="proposal", appid=294100, architecture=["weather", "scent"], code=["scent-trail", "rain-washout", "scent-memory", "investigation"]),
)


def scenarios(rows):
    """Group equivalent authored requests. Never grade two plausible labels as a single answer."""
    grouped = {}
    for row in rows:
        if not row.get("definition"):
            continue
        request = row["request"]
        key = gamedev._joined(request)
        if not key:
            raise ValueError(f"Empty request in {row['term']}")
        if key not in grouped:
            grouped[key] = dict(query=request, expected=[], topic=row["topic"])
        grouped[key]["expected"].append(row["term"])
    return list(grouped.values())


def blind_index(glossary):
    """Keep definitions and technical names, hide all player phrases and exact query routes."""
    records = [{**record, "phrases": [], "examples": [],
                "row": {}}
               for record in glossary.records]
    return vocabulary.GlossaryRanking(records, {})


def evaluate(rows, terms, *, limit=None, failures=False):
    return _retrieval(vocabulary.GlossaryIndex(rows, terms), limit, failures)


def _retrieval(glossary, limit, failures):
    held_out = blind_index(glossary)
    cases = scenarios(glossary.rows)[:limit]
    topics = defaultdict(Counter)
    total = Counter()
    misses = []
    for item in cases:
        query = item["query"]
        truth = set(item["expected"])
        # Normal retrieval includes the published requests. Its score is a
        # regression check, not an estimate of performance on novel wording.
        normal = glossary.search(query, limit=1)["results"]
        predicted = [r["term"] for _, r in held_out.search(query, limit=5)]
        result = dict(requests=1, replay=int(bool(normal) and normal[0]["term"] in truth),
                      blind_first=int(bool(predicted) and predicted[0] in truth),
                      blind_top5=int(bool(truth.intersection(predicted))))
        topics[item["topic"]].update(result)
        total.update(result)
        if failures and (not result["blind_first"] or not result["replay"]):
            misses.append({**item, "ranked": predicted, "replay": [r["term"] for r in normal]})
    return {"total": dict(total), "topics": dict(topics), "failures": misses}


def contracts(designer, tests):
    """Check signed requirements and dependency order, including unresolved requests."""
    errors, seen = [], set()
    for example in tests:
        query = example["query"]
        key = gamedev._joined(query)
        if not key or key in seen:
            raise ValueError("Design queries must be unique and nonempty")
        seen.add(key)
        design = designer.design(query)
        actual = {m["id"] for m in design["mechanisms"]}
        problems = []
        if not set(example["include"]) <= actual:
            problems.append("missing mechanism")
        if set(example["exclude"]) & actual:
            problems.append("excluded mechanism present")
        if "edge" in example:
            source, target, required = example["edge"]
            if not any(edge["source"] == source and edge["target"] == target and required in edge["rule"]
                       for edge in design["interactions"]):
                problems.append("interaction missing or incorrect")
        if example["status"] != design["status"]:
            problems.append("unexpected status")
        phase = {k: i for i, p in enumerate(design["phases"]) for k in p["mechanisms"]}
        if len(phase) != sum(len(p["mechanisms"]) for p in design["phases"]):
            problems.append("duplicate phase member")
        dependencies = {(dep, m["id"]) for m in design["mechanisms"] for dep in m["requires"]}
        edges = {(e["source"], e["target"]) for e in design["interactions"]}
        if (dependencies | edges).intersection(map(tuple, example.get("forbid_dependencies", []))):
            problems.append("unexpected prerequisite")
        for source, target in example.get("requires", []):
            if (source, target) not in dependencies or phase.get(source, len(phase)) >= phase.get(target, -1):
                problems.append(f"expected {source} before {target}")
        if set(phase) != actual or any(phase.get(dep, len(phase)) >= phase[m["id"]]
                                       for m in design["mechanisms"] for dep in m["requires"]):
            problems.append("invalid build order")
        if problems:
            errors.append({**example, "observed": sorted(actual), "status_seen": design["status"],
                           "problems": problems})
    return {"count": len(seen), "passed": len(seen) - len(errors), "failures": errors}


def _check_evidence(case, result, glossary, wrong, missing):
    """Check against the unpaged observations, independently of the answer filter."""
    appid = case["appid"]
    title = (result.get("profile") or {}).get("game")
    listing = f"https://store.steampowered.com/app/{appid}/"
    for row in result["glossary"]:
        for example in row.get("examples", ()):
            url = example["url"]
            steam = url.startswith("https://store.steampowered.com/app/")
            if (steam and url != listing) or (not steam and example["game"] != title):
                wrong.append(f"unrelated game evidence in {row['term']}")
                break
    if term := case.get("evidence"):
        expected = [e for r in glossary.rows if r["term"] == term
                    for e in r.get("examples", ()) if e["url"] == listing]
        row = next((r for r in result["glossary"] if r["term"] == term), {})
        if not expected or row.get("examples") != expected[:6]:
            missing.append("missing or changed scoped observations")
        if (row.get("example_count") != len(expected) or row.get("example_offset") != 0
                or row.get("next_offset", -1) != (6 if len(expected) > 6 else None)):
            missing.append("incorrect scoped pagination")


def _check_route(case, found, result, glossary):
    wrong, missing = [], []
    expected = case["status"]
    mechanic = case.get("mechanic")
    wanted = {mechanic} if mechanic else set(case.get("reviewed", []))
    brief = result["brief"] or {}
    actual = dict(status=result["status"], resolution=found["status"], score=found["score"],
                  mechanic=(found["term"] or {}).get("id"), game=(result["game"] or {}).get("title"),
                  appid=result.get("profile", {}).get("appid"), games=result.get("game_choices", []),
                  reviewed=[r["id"] for r in result["reviewed"]], selected=brief.get("selected", []),
                  choices=[r["id"] for r in result["choices"]], excluded=brief.get("excluded", []),
                  glossary=[r["term"] for r in result["glossary"]],
                  architecture=[m["id"] for m in result.get("architecture", {}).get("mechanisms", [])],
                  code=[m["id"] for m in result.get("implementations", [])])
    confident = found["status"] in ("match", "exact")
    if mechanic:
        if found["status"] == "game" or (confident and actual["mechanic"] != mechanic):
            wrong.append("resolver selected another target")
        elif not confident or (found["score"] or 0) < gamedev.MIN_GRAPH_SCORE:
            missing.append("no confident mechanic resolution")
    if case.get("choices") and found["status"] != "choices":
        (wrong if confident or found["game"] else missing).append("resolver did not preserve alternatives")
    if expected == "game" and found["status"] != "game":
        (wrong if confident else missing).append("resolver missed the game")

    if expected == "abstain":
        if actual["status"] not in ("unknown", "clarify"):
            wrong.append("answered unsupported game question")
    elif actual["status"] != expected:
        committed = actual["status"] in ("proposal", "glossary", "mixed", "profile", "game")
        partial_profile = actual["status"] == "profile" and case.get("appid") == actual["appid"]
        (wrong if committed and not partial_profile else missing).append("unexpected answer status")
    for key in ("game", "appid"):
        if case.get(key) != actual[key]:
            (wrong if actual[key] is not None else missing).append("incorrect " + key)
    for key in ("reviewed", "selected"):
        if set(actual[key]) - wanted:
            wrong.append("unexpected " + key + " mechanic")
        if wanted - set(actual[key]):
            missing.append("missing " + key + " mechanic")
    for key in ("choices", "excluded", "games", "architecture", "code"):
        if not set(case.get(key, [])) <= set(actual[key]):
            missing.append("missing " + key)
        if key in ("choices", "games", "code") and key in case and set(actual[key]) - set(case[key]):
            wrong.append("unexpected " + key)
    if set(actual["code"]) & set(case.get("excluded", [])):
        wrong.append("implemented an excluded mechanic")
    if set(actual["excluded"]) & wanted:
        wrong.append("excluded a requested mechanic")
    if expected != "proposal" and any(result.get(k) for k in
                                      ("implementations", "architecture", "intent", "engine_guidance")):
        wrong.append("unsolicited design work")
    if expected in ("game", "profile") or case.get("games"):
        if brief or (expected != "game" and result["choices"]):
            wrong.append("unsolicited mechanics for a game question")
    if expected == "profile":
        _check_evidence(case, result, glossary, wrong, missing)
    if wrong or missing:
        return {**case, "observed": actual, "kind": "wrong_confident" if wrong else "incomplete",
                "problems": wrong + missing}


def integrated(catalog, glossary, profile_rows, tests=ROUTING_CASES):
    """Grade the final answer, including any overrides of the raw resolver."""
    index = gamedev.LookupIndex(*catalog[:2])
    errors, seen = [], set()
    for case in tests:
        query = case["query"]
        key = gamedev._joined(query)
        if not key or key in seen:
            raise ValueError("Routing queries must be unique and nonempty")
        seen.add(key)
        found = index.resolve(query)
        result = answer.answer(query, "bevy", catalog=catalog, glossary=glossary,
                               profile_rows=profile_rows, index=index)
        if error := _check_route(case, found, result, glossary):
            errors.append(error)
    if not seen:
        raise ValueError("No routing queries")
    counts = Counter(e["kind"] for e in errors)
    return dict(count=len(seen), passed=len(seen) - len(errors), failures=errors,
                wrong_confident=counts["wrong_confident"], incomplete=counts["incomplete"])


def _report(args):
    terms, games = gamedev.load(ROOT / "data")
    graph = gamedev.load_graph(ROOT / "data", terms)
    rows = vocabulary.load(ROOT / "vocabulary")
    glossary = vocabulary.GlossaryIndex(rows, terms)
    report = _retrieval(glossary, args.limit, args.failures)
    if not args.topics:
        del report["topics"]
    designer = systems.SystemDesigner(rows, terms, graph, games)
    tests = json.loads((ROOT / "research/design-queries.json").read_text(encoding="utf-8"))
    report["designs"] = contracts(designer, tests)
    report["integrated"] = integrated((terms, games, graph), glossary, profiles.load())
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--limit", type=int, help="maximum number of glossary queries")
    parser.add_argument("--failures", action="store_true", help="include individual ranking misses")
    parser.add_argument("--topics", action="store_true", help="report topic breakdowns")
    parser.add_argument("--strict", action="store_true", help="fail on missed replay, routing or design contracts")
    args = parser.parse_args(argv)
    if args.limit is not None and args.limit < 1:
        parser.error("limit must be positive")
    report = _report(args)
    totals = report["total"]
    report["strict_failures"] = (totals["requests"] - totals["replay"] +
                                 len(report["designs"]["failures"]) + len(report["integrated"]["failures"]))
    print(json.dumps(report, indent=2))
    return int(args.strict and report["strict_failures"] > 0)


if __name__ == "__main__":
    sys.exit(main())
