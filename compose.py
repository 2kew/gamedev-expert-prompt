"""Compose a proposed build brief from the reviewed graph. No project changes."""
import argparse
import json
import re
import sys

import gamedev
import lessons
import systems
from project import inspect_project

LAND = "landing-recovery"
# These are alternative readings of a request, not prerequisites.
DECISIONS = [
    (r"\bland(?:ing)? (?:a |the |my )?(?:punch|hit|blow|strike)\b",
     ["hitstop", "slow-motion"], "Freeze just the fighters on contact, or slow the whole scene?"),
    (r"\b(?:stop|prevent) .*(?:attack|swing).*again",
     ["cooldown", "recovery"], "Delay only that attack, or make the character finish the swing before acting?"),
]
POSE = re.compile(r"\b(?:keep|preserve|retain) (?:\w+ ){0,4}(?:momentum|speed)|without (?:losing|reducing|slowing)|(?:don't|dont|do not|never|no) (?:slow|brak)|pose only|visual only")
EXCEPTION = re.compile(r"\b(?:unless|except|skip|excluding|but not|other than)\b")
NEG = re.compile(r"\b(?:" + systems._NEGATIVE + r"|don't|dont|do not|must not|should not|can't|cannot)\s+")
NEGATIVE_START = re.compile(r"^(?:don't|dont|do not|never|no|avoid|exclude|disable|remove|without)\b")
WALL = re.compile(r"\bwall[- ]?jump")
LANDING_RULES = [
    "Fast begins at 5 m/s of support-relative horizontal takeoff speed. High begins at 1.5 m peak rise. "
    "Keep that selection through recovery. Test speeds are contact and exit in m/s.",
    "Consume eligible contact once. Cancel on jump, forced movement, lost support or respawn.",
    "Compare just below and at both thresholds. A hard cutoff can reverse exit speeds. "
    "Smooth the transition only inside cases that permit braking.",
]
POSES = ["soft step", "running step", "deep knee bend", "braced running landing"]


def landing_cases(mode):
    """Return structured proposals for ordinary jumps, using stock example units."""
    rows = []
    for height, duration, blend in (("low", 80, 40), ("high", 160, 70)):
        for speed, rate, contact in (("slow", 4, 3), ("fast", 10, 7)):
            skip = mode == "pose" or (
                mode == "only-high" and height != "high" or
                mode == "only-fast" and speed != "fast" or
                mode == "except-fast" and speed == "fast" or
                mode == "except-high" and height == "high" or
                mode == "slow-low" and (speed == "fast" or height == "high") or
                mode == "except-fast-high" and speed == "fast" and height == "high")
            rate = 0 if skip else rate
            rows.append(dict(speed=speed, height=height, brake=rate, pose=POSES[len(rows)], duration_ms=duration,
                             blend_ms=blend, contact=contact, exit=round(contact-rate*duration/1000, 2)))
    return rows


def landing_mode(text):
    if re.search(r"\b(?:short|small|low) hops?.*(?:keep|not stop).*but.*(?:big|high) jump", text):
        return "only-high"
    if re.search(r"\b(?:keep some speed|dash\w*|scripted|knockback)\b", text):
        return None
    split = EXCEPTION.split(text, 1)
    before, after = split[0], split[1] if len(split) == 2 else ""
    if after and any(not re.search(r"\b(?:fast|high|sprint\w*|wall[- ]?jump\w*)\b", part)
                     for part in re.split(r"\b(?:and|or)\b|,", after)):
        return None
    if POSE.search(before):
        if after and not WALL.search(after):
            return None
        if WALL.search(before) and not re.search(r"\b(?:all|every|any|ordinary|normal)\b", before):
            return "wall-only"
        return "pose"
    if re.search(r"\bonly\b", before):
        if after:
            return None
        fast, high = re.search(r"\bfast\b", before), re.search(r"\bhigh\b", before)
        if bool(fast) == bool(high):
            return None
        return "only-fast" if fast else "only-high"
    fast = bool(re.search(r"\b(?:fast|sprint\w*)\b", after))
    high = bool(re.search(r"\bhigh\b", after))
    if fast and high:
        if re.search(r"\bor\b", after):
            return "slow-low"
        if re.search(r"\band\b", after):
            return "except-fast-high"
        return None
    if fast or high:
        return "except-fast" if fast else "except-high"
    if after and not WALL.search(after):
        return None
    return "brake"


def resolve_request(text, terms, games, index=None):
    # Preserve a whole authored request before considering clause boundaries.
    owners = (index._owners.get(gamedev._phrase_key(text), ()) if index is not None
              else gamedev._phrase_owners(text, terms))
    for pattern, ids, question in DECISIONS:
        if re.search(pattern, text):
            return [], ids, [question]
    if len(owners) == 1:
        return [owners[0]["id"]], [], []
    if re.search(r"\b(?:or|versus|vs)\b", text) and not EXCEPTION.search(text):
        named = gamedev._mentioned(text, terms)
        if len(named) > 1:
            return [], sorted(named), ["Which behavior should take priority?"]
    if re.search(r"\b(?:jump|press|tap).*\bbefore\b.*\bland", text):
        # Explicitly storing the input rules out an immediate midair jump.
        if NEGATIVE_START.match(text):
            return [], [], ["What should happen instead? Keep the stated exclusion."]
        if (re.search(r"\b(?:remember|store|queue|buffer|save)\s+(?:(?:my|the|an?|early|next) )*"
                      r"jump(?:\s+(?:button|input|press|tap|command))?\b", text)
                and not re.search(r"\b(?:not|never|no|without|instead|or|and)\b|n't", text)):
            return ["jump-buffering"], [], []
        return [], ["jump-buffering", "double-jump"], ["Store an early press until touchdown, or jump in midair?"]
    if re.search(r"\b(?:land(?:ings?|s)?|touch ?down|hit the ground)\b", text) and (
            POSE.search(text) or re.search(r"\b(?:slow|brak\w*|heav\w*|jump\w*|weight|recovery)\b", text)
            ) and not re.search(r"\b(?:plane|aircraft|ship|punch|blow|strike)\b", text):
        if re.match(r"(?:no |remove |disable |don't add |do not add )landing (?:recovery|lag|penalty)", text):
            return [], [], ["Should a landing leave both the pose and speed unchanged?"]
        principal = EXCEPTION.split(text, 1)[0]
        extras = gamedev._mentioned(principal, terms) - {LAND, "wall-jump", "dash", "recovery", "deceleration"}
        for clause in re.split(r"\s+(?:and|plus|with)\s+|[,;+]", principal):
            named = gamedev._term_named(clause.strip(), terms)
            if named and named["id"] != LAND:
                extras.add(named["id"])
        return [LAND, *sorted(extras)], [], []
    if NEGATIVE_START.match(text):
        return [], [], ["What should happen instead? Keep the stated exclusion."]
    selected, choices, questions = [], [], []
    index = index or gamedev.LookupIndex(terms, games)
    for part in re.split(r"\s+(?:and|plus|with|then|followed by)\s+|[,;+.?!:\n]", text):
        if not part.strip():
            continue
        clause = re.sub(r"^(?:(?:first|then|next|finally|also|please|add|enable|use|include) )+", "", part.strip())
        if not clause or clause in {"then", "next", "finally", "first"}:
            continue
        found = index.resolve(clause)
        if found["term"]:
            selected.append(found["term"]["id"])
        else:
            choices.extend(t["id"] for t in found["suggestions"])
            questions.append(f"Confirm what should happen for “{part.strip()}”.")
    return selected, choices, questions


def compose(query, include=(), exclude=(), engine=None, project=None, *, catalog=None, index=None):
    if catalog is None:
        terms, games = gamedev.load(gamedev.DATA_DIR)
        graph = gamedev.load_graph(gamedev.DATA_DIR, terms)
    else:
        terms, games, graph = catalog
    if graph is None:
        raise ValueError("Composition needs data/graph.json.")
    by_id = {t["id"]: t for t in terms}
    for key in (*include, *exclude):
        if key not in by_id:
            raise ValueError(f"Unknown reviewed mechanic ID {key!r}.")
    scan = inspect_project(project) if project else None
    if scan and scan["engine"] != "unknown":
        if engine and engine != scan["engine"]:
            raise ValueError("Engine override conflicts with the project markers.")
        engine = scan["engine"]
    text = query.lower().replace("’", "'").strip(" .!?")
    # Use the same list and instruction boundaries as the systems handoff.
    veto = set(exclude)
    index = index or gamedev.LookupIndex(terms, games)
    owners = index._owners.get(gamedev._phrase_key(text), ())
    names = index._names.get(gamedev._joined(text))
    exact = terms[names[0][0]] if names else None
    positive = text
    wanted, negatives, exceptions, alternatives = systems.scope(systems._normalize(text))
    if not (owners or exact):
        for fragment in negatives:
            veto.update(gamedev._mentioned_ids(fragment, index._mentions))
        jump_context = bool(re.search(r"\b(?:jumps?|jumping|coyote time)\b", " ".join(wanted)))
        denied_windows = lessons.jump_windows(" ".join(negatives), jump_context=jump_context)
        for timing in denied_windows:
            veto.add("jump-buffering" if timing == "early" else "coyote-time")
        # Resolve a stored button press before the general landing-recovery rule.
        normalized = [lessons.normalize_stored_jump(part) for part in wanted]
        if normalized != wanted or (denied_windows and not wanted) or (negatives or exceptions) and not (
                POSE.search(text) or LAND in gamedev._mentioned_ids(text, index._mentions)
                or re.search(r"\b(?:land(?:ings?|s)?|touch ?down|hit the ground)\b", text)):
            positive = " ".join(("or " if i in alternatives else "and " if i else "") +
                                part.removesuffix(" with").removesuffix(" but")
                                for i, part in enumerate(normalized))
    if exact:
        ids, choices, questions = [exact["id"]], [], []
    elif not positive:
        ids, choices, questions = [], [], ["What should happen instead? Keep the stated exclusion."]
    else:
        ids, choices, questions = resolve_request(positive, terms, games, index)
    if exceptions and LAND not in ids and not (owners or exact):
        questions.append("Which actions change under the exception, and what happens when it ends?")
    if alternatives and not (owners or exact or questions):
        questions.append("Which alternative should be implemented first?")
    if any(key not in by_id for key in ids + choices):
        questions.append("This catalog lacks one of the suggested mechanics. Verify the behavior first.")
    choices = [key for key in choices if key in by_id and key not in veto]
    # General input timing can match a jump example lexically even though
    # the request concerns a rhythm note or a combo chain.
    if (re.search(r"\b(?:early|late) (?:press(?:es)?|inputs?)\b", text)
            and not re.search(r"\b(?:jumps?|jumping|coyote|ledge|land(?:ing)?)\b", text)):
        choices = [key for key in choices if key not in {"jump-buffering", "coyote-time"}]
    ids = list(dict.fromkeys(k for k in [*ids, *include] if k in by_id))
    selected = [key for key in ids if key not in veto]
    if not selected and not questions:
        questions.append("The requested mechanic is excluded. What behavior should replace it?")
    mode, cases = None, []
    if LAND in selected:
        # Independent actions can appear before or after the landing clause.
        # Keep conditional dash wording intact so it still asks about eligibility.
        landing_text = re.sub(r"^(?:dash|knockback)(?:\s+(?:and|plus|with)\s+|$)", "", text)
        landing_text = re.sub(r"\s+(?:and|plus|with)\s+(?:a )?(?:dash|knockback)$", "", landing_text)
        mode = landing_mode(landing_text)
        if mode == "wall-only" and "wall-jump" in veto:
            mode = None
        if "deceleration" in veto and mode and mode != "wall-only":
            if mode != "pose" and re.search(r"\b(?:slow|brake|braking)\b", positive):
                mode = None
                questions.append("A slowdown needs a change of speed. Would visual weight alone work?")
            else:
                mode = "pose"
        if "animation-blending" in veto and mode != "wall-only":
            mode = None
            questions.append("Should the controller apply braking without changing the pose?")
        if not mode:
            if not questions:
                questions.append("Which jump states should bypass recovery? Confirm them before choosing rates.")
            selected.remove(LAND)
            choices.append(LAND)
        elif mode != "wall-only":
            cases = landing_cases(mode)
    edges, parts, conflicts, techniques = [], {}, [], {}
    def add(key):
        if key in parts:
            return
        node = graph["nodes"].get(key, {})
        for edge in gamedev.links_from(graph, key):
            target = edge["target"]
            if key == LAND:
                if mode == "wall-only":
                    if target not in ("wall-jump", "state-machine", "ground-detection", "jump-buffering"):
                        continue
                elif mode == "pose" and target in ("deceleration", "planar-speed"):
                    continue
                if target == "animation-blending":
                    edge.update(type="interacts", why="Blend an in-place knee bend independently of speed.")
            if target in veto:
                if edge["prerequisite"]:
                    conflicts.append(f"{key} requires excluded {target}. Choose another approach.")
                continue
            if key in selected or edge["prerequisite"] or target in selected:
                edges.append(edge)
            if edge["prerequisite"]:
                add(target)
        term = by_id[key]
        rule, tests = term["implementation"], node.get("tests", [])
        if key == "deceleration" and LAND in selected and key not in selected:
            rule = "Replace normal drive during active braking. Subtract rate times elapsed seconds, limited to the remaining window."
            tests = ["Hold forward across touchdown. Neither drive nor root motion should apply a second velocity change."]
        if key == LAND:
            rule = ("Track a wall launch until touchdown. Bypass recovery once. Leave ordinary jumps unchanged."
                    if mode == "wall-only" else
                    "Blend an in-place knee bend. Keep normal movement and apply no additional brake."
                    if mode == "pose" else
                    "Use the case table instead of stock rates. Apply braking once to current planar speed, "
                    "clamping at zero. A zero rate leaves normal movement intact. Blend the pose independently.")
            tests = (["Compare ordinary jumps before and after the change. They must behave identically."]
                     if mode == "wall-only" else ["Verify every case on level ground with no other forces. "
                     "Check speed separately from knee bend at 30 and 120 updates per second."])
            if "wall-jump" not in veto:
                tests.append("A wall launch skips recovery. A later ordinary jump follows its own rule.")
            if "jump-buffering" not in veto:
                tests.append("If a buffered jump is legal, it takes priority over recovery.")
        parts[key] = dict(id=key, term=term["term"], selected=key in selected, rule=rule, tests=tests,
                          examples=[gamedev._example(term, games, k) for k in term["examples"]])
        if engine:
            for technique in node.get("techniques", []):
                techniques[technique] = graph["techniques"][technique]["engines"][engine]
    for key in selected:
        add(key)
    if mode in ("pose", "wall-only") and "deceleration" in selected:
        conflicts.append("Clarify where deceleration applies. The protected landings must keep their speed.")
    conflicts.extend(f"{key} was both included and excluded. Resolve the conflict first."
                     for key in sorted(set(ids) & veto))
    return dict(query=query, status="conflict" if conflicts else "clarify" if questions else "proposal",
                selected=selected, excluded=sorted(veto), choices=list(dict.fromkeys(choices)),
                questions=questions, conflicts=conflicts, components=list(parts.values()), links=edges,
                landing_mode=mode, cases=cases, landing_rules=LANDING_RULES if cases else [],
                engine=engine, techniques=techniques, project=scan)


def markdown(result):
    lines = ["# Mechanics brief", "", result["query"], "", "Status — " + result["status"]]
    if result["excluded"]:
        lines += ["Leave out " + ", ".join(result["excluded"])]
    if result["choices"]:
        lines += ["Possible readings — " + ", ".join(result["choices"])]
    lines += result["questions"] + result["conflicts"]
    if result["status"] != "proposal":
        lines += ["Resolve open questions or conflicts before implementing."]
    if scan := result["project"]:
        lines += ["", f"## Project · {scan['engine']} {scan['version'] or ''}".rstrip()]
        for e in scan["evidence"]:
            path = re.sub(r"([\\\x60*_\[\]<>])", r"\\\1", e["path"])
            lines.append(f"- {path}:{e['line']} — {e['detail']}")
        lines += scan["warnings"] + scan["guidance"]
    if result["components"]:
        lines += ["", "## Proposed build order"]
    for part in result["components"]:
        reason = "selected" if part["selected"] else "prerequisite"
        lines += [f"- {part['term']} [{part['id']}] ({reason}) — {part['rule']}"]
    if result["cases"]:
        lines += ["", "## Ordinary jumps · playtest values", *result["landing_rules"],
                  "", "| Takeoff | Rise | Brake m/s² | Window ms | Pose | Blend ms | Speed |",
                  "|---|---|---|---|---|---|---|"]
        lines += ["| {speed} | {height} | {brake} | {duration_ms} | {pose} | {blend_ms} | {contact} → {exit} |".format(**r)
                  for r in result["cases"]]
    for kind, title in (("exception", "Priority"), ("interacts", "Integration checks"), ("alternative", "Other options")):
        links = [e for e in result["links"] if e["type"] == kind]
        if links:
            lines += ["", "## " + title] + ["- {source} → {target} — {why}".format(**e) for e in links]
    if result["techniques"]:
        lines += ["", f"## {result['engine']} suggestions"]
        lines += ["- {advice} {url}".format(**t) for t in result["techniques"].values()]
    if result["components"]:
        lines += ["", "## Verify"] + ["- " + test for c in result["components"] for test in c["tests"]]
    # Keep one general overview per URL, but preserve distinct claims within a document.
    examples = {}
    for part in result["components"]:
        if part["selected"]:
            for game in part["examples"]:
                key = (game["title"], game["url"], game["observation"]) if "locator" in game else game["url"]
                examples[key] = game
    if examples:
        lines += ["", "## Observed in games"]
        for game in examples.values():
            lines.append("- [{title}]({url}) — {observation}".format(**game))
            if "locator" in game or "kind" in game:
                lines.append("  " + gamedev._source_note(game))
    return "\n".join(lines)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("goal", type=gamedev._query)
    parser.add_argument("--with", dest="include", action="append", default=[], metavar="ID")
    parser.add_argument("--exclude", action="append", default=[], metavar="ID")
    parser.add_argument("--project", metavar="PATH")
    parser.add_argument("--engine", choices=gamedev.ENGINES)
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    try:
        result = compose(args.goal, args.include, args.exclude, args.engine, args.project)
    except (ValueError, OSError, gamedev.DataError) as exc:
        parser.error(str(exc))
    print(json.dumps(result, indent=2) if args.json else markdown(result))


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    main()
