"""Project-aware discovery. No game execution or network access."""
import argparse
import json
import re
import sys

import diagnostics
import game_memory
import gamedev
import lessons
import project
import project_facts
import recipes
import teaching
import vocabulary


def local_profile(root, scan):
    """Recheck the game on every turn. Memory never supersedes an engine marker."""
    snapshot = game_memory.read(root)
    facts = project_facts.inspect(root, scan)
    fps = target(snapshot)
    return dict(engine=scan["engine"], version=scan["version"], memory=snapshot,
                fps=fps, frame_budget_ms=1000 / fps if fps else None, **facts)


def target(snapshot):
    for entry in snapshot["entries"]:
        if (entry["category"], entry["key"]) == ("budget", "fps"):
            fps = entry["value"]
            if type(fps) not in (int, float) or not 1 <= fps <= 10000:
                raise ValueError("Save the fps budget as a JSON number from 1 through 10000.")
            return fps


def _matches(text, pattern):
    return bool(re.search(r"\b(?:" + pattern + r")\b", text))


_LIGHTING = r"lighting|light shafts?|sunbeams?|reflections?|fog|beams? of light|god rays|light (?:energy|intensity)"

# A question is an integration decision, never an instruction to add a mechanic.
# Each row has a veto pattern, owner, boundary to decide and observable experiment.
_DECISIONS = (
    (r"dodg\w*|evad\w*|roll dodge", (
        (r"cancel\w*|attack\w*", "Attack commitment", "When can an attack release control to the dodge?",
         "Press mid-swing and on the first free tick. Check state and damage eligibility separately."),
        (teaching.NO_IMMUNITY, "Invulnerability frames", "Which part of the motion protects the player?",
         "Strike one tick before, inside and exactly at the end of protection."),
        (r"stamina|energy", "Stamina", "Does a rejected request spend resources?",
         "Try one unit short, at cost and with a duplicate input. Charge once on acceptance."),
        (r"recover\w*|cooldown", "Recovery", "How soon can another action start?",
         "Hold the input through recovery and check for an accidental second action."),
        (r"enem\w*|tracking", "Enemy tracking", "When does an enemy stop adjusting its aim?",
         "Dodge across the attack line just before and just after aim locks."))),
    (_LIGHTING, (
        (r"exposure|adaptation", "Exposure", "Should the player read the interior and the bright exterior at once?",
         "Lock the camera and exposure. Change one light, then cross the doorway and watch for clipping."),
        (r"silhouettes?|contrast", "Silhouette contrast", "Which landmark or threat has to stay readable?",
         "Walk a dark actor across the brightest background at the intended play distance."),
        (r"materials?|roughness", "Material roughness", "Should polished and rough surfaces reflect equally?",
         "Pan across adjacent materials under the same source. Compare the width of the highlight."))),
    (r"jumps?|jumping|jump buffering|coyote time|takeoff", (
        (r"buffer\w*|early (?:press\w*|jump\w*)", "Input order", "When does the controller accept a supported press?",
         "Test the last supported tick before movement, then an early press on landing. Consume each accepted press once."),
        (r"ground\w*|support", "Ground detection", "What counts as losing support on a slope or a moving platform?",
         "Cross a seam, walk off and deliberately jump. Only the deliberate jump should consume a takeoff."),
        (r"respawn\w*|reset", "Input lifetime", "What clears a pending action?",
         "Press once before death. Respawn on solid ground and check that no stale input fires."))),
    (r"guards?|stealth|losing sight|enemy ai|enemies search", (
        (r"sight|memory|vision", "Last known position", "Which observation lets the pursuer update the goal?",
         "Disappear at one corner and silently escape in opposite directions. Compare the first search waypoint."),
        (r"search|patrol", "Search budget", "When should the search expire?",
         "Block the last waypoint and check that the guard can leave search even without reaching it."))),
    (r"combat|attacks?|melee|impact|hitstop|hit stop|strikes?", (
        (r"feedback|hitstop|hit stop", "Impact feedback", "Is the delay before contact or after it?",
         "Record input, first contact, first feedback and the next free action on the same clock."),)),
    (r"shop\w*|prices?|purchas\w*|buy\w*|trading", (
        (r"stock|inventory", "Stock reservation", "Who gets the final unit and which quote applies?",
         "Race two orders for the last unit. Retry the same winning ID after restock and check for a duplicate charge."),
        (r"restock\w*|replenish\w*", "Price refresh", "Which event refreshes a displayed quote?",
         "Cross a price boundary in both directions while another buyer keeps an old quote open."))),
)


def _advice(profile, goal, veto, scan):
    notes = []
    configured = {f["key"]: f["value"] for f in profile["facts"] if f["kind"] == "configured"}
    fps = profile["fps"]
    if fps:
        notes.append(f"At {fps:g} fps the entire frame has {1000/fps:.2f} ms. Compare slow frames on target hardware.")
        cap = configured.get("max_fps")
        if cap and cap < fps:
            notes.append(f"The configured cap of {cap:g} fps is below the target. Verify the runtime cap first.")
    step = configured.get("fixed_timestep_seconds")
    hz = configured.get("physics_ticks_per_second")
    if hz:
        step = 1 / hz
    if step and _matches(goal, r"jump\w*|dodg\w*|combat|attacks?|timing|coyote time"):
        notes.append(f"A physics tick takes {step*1000:.4g} ms. Test both edges in simulation ticks, independent of rendering.")
    if _matches(goal, _LIGHTING):
        pipeline = configured.get("render_pipeline")
        if pipeline:
            notes.append(f"Check effect support in the configured {pipeline} pipeline before choosing a technique.")
        if pipeline in ("Compatibility", "Mobile") or configured.get("export_platform") in ("Android", "iOS", "Web"):
            notes.append("Start with the static light contribution. Profile one moving light in isolation before adding full-screen passes.")
        for key in ("volumetric_fog_enabled", "ssao_enabled", "fog_enabled"):
            if configured.get(key) and not veto:
                notes.append(f"The scene declares {key}. Toggle the existing effect first and verify which environment is active.")
    if (_matches(goal, r"dodg\w*|combat|purchas\w*|shop\w*|jump\w*")
            and not _matches(veto, r"network\w*|multiplayer|server\w*")
            and (any(e["kind"] == "networking" for e in scan.get("evidence", ()))
                 or _matches(goal, r"co op|network\w*|online|multiplayer|server\w*"))):
        notes.append("Verify who owns the action. Replay a delayed or duplicated request and compare both peers after correction.")
    return notes


def _id(text):
    return re.sub("[^a-z0-9]+", "-", text.casefold()).strip("-")


_CHOICES = {
    "i-frames": ("iframes", "invulnerability-frames", "invincibility", "immunity"),
    "coyote": ("coyote-time",), "buffer": ("jump-buffering",),
    "reflections": ("screen-space-reflections", "ssr"), "shafts": ("volumetric-lighting", "light-shafts", "volumetric-fog"),
    "distance": ("distance-fog",), "height": ("height-fog",), "local": ("local-fog-volume",),
    "occlusion": ("ambient-occlusion",), "bounce": ("global-illumination",),
    "shadows": ("penumbra", "soft-shadows"),
}


def memory_rules(profile):
    entries = profile.get("memory", {}).get("entries", [])
    blocked = {e["key"] for e in entries if e["category"] == "constraint" and e["value"] == "exclude"}
    preferred = {e["key"] for e in entries if e["category"] == "decision" and e["value"] == "prefer"}
    for key, aliases in _CHOICES.items():
        if blocked.intersection((key, *aliases)):
            blocked.update((key, *aliases))
        if preferred.intersection(aliases):
            preferred.add(key)
    return blocked, preferred - blocked


def unavailable(blocked, graph):
    """Hide choices whose required dependencies conflict with saved decisions."""
    if not blocked:
        return blocked
    parents = {}
    for source, node in graph["nodes"].items():
        for edge in node.get("links", ()):
            if edge["type"] == "requires":
                parents.setdefault(edge["target"], []).append(source)
    denied = set(blocked)
    pending = list(denied)
    while pending:
        for parent in parents.get(pending.pop(), ()):
            if parent not in denied:
                denied.add(parent)
                pending.append(parent)
    return denied


def reconcile(result, blocked, implementation_ids):
    """Stop a conflicting plan before source generation. Never silently change a saved rule."""
    if not blocked:
        return
    brief = result.get("brief") or {}
    targeted = set(brief.get("selected", ()))
    targeted.update(part["id"] for part in brief.get("components", ()))
    if brief:
        targeted.update(link["target"] for link in brief["links"] if link["prerequisite"])
        brief["links"] = [link for link in brief["links"]
                          if link["target"] not in blocked and link["source"] not in blocked]
    targeted.update(implementation_ids)
    targeted.update(a["id"] for a in result.get("architecture", {}).get("mechanisms", ()))
    targeted.update(_id(r["term"]) for r in result["reviewed"])
    targeted.update(_id(o["title"]) for o in result.get("intent", {}).get("options", ()))
    goal, _, _ = teaching._scope(recipes.normalize_constraints(result["query"]))
    names = gamedev._runs(goal)
    # Short IDs like 'local' and 'height' are menu identifiers, not stand-alone terms.
    targeted.update(k for k in blocked if k not in _CHOICES and gamedev._joined(k) in names)
    if not targeted.intersection(blocked):
        return
    result.update(status="clarify", choices=[], reviewed=[], glossary=[], candidates=[], brief=None)
    result["project_conflicts"] = sorted(targeted.intersection(blocked))
    for key in ("intent", "lesson", "architecture", "engine_guidance"):
        result.pop(key, None)
    result["warnings"].append("A saved exclusion affects this plan. Confirm the allowed scope before building.")


def discover(result, catalog, rows):
    """Return a bounded set of decision points, without changing design authorization."""
    terms, games, graph = catalog
    profile = result.get("local_profile", {})
    scan = result.get("project") or {}
    blocked, _ = memory_rules(profile)
    unavailable_terms = unavailable(blocked, graph)
    goal, veto, alternatives = teaching._scope(lessons.normalize_atmosphere(
        recipes.normalize_constraints(result["query"])))
    if not lessons.atmospheric(result["query"]):
        goal = re.sub(r"\bfog\b", "", goal).strip()
    veto = " ".join([veto, recipes.scope(result["query"])[1],
                     *(k.replace("-", " ") for k in sorted(blocked))]).strip()
    if "early" in lessons.jump_windows(veto, jump_context=True):
        veto += " jump buffering"
    guide = result.get("guidance", {})
    focus = guide.get("selected", [])
    anchors = list((result.get("brief") or {}).get("selected", ()))
    anchors.extend(m["id"] for m in result.get("architecture", {}).get("mechanisms", []) if not m["inferred"])
    names = {c["term"] for c in guide.get("choices", [])}
    anchors.extend(t["id"] for t in terms if t["term"] in names)
    if focus:
        anchors = [t["id"] for t in terms if t["term"] in names]
        goal = " ".join(sorted(names)).casefold()
    goal = re.sub(r"\b(?:" + teaching.OTHER_REFLECTIONS + r"|jump scares?|jump cuts?)\b", "", goal).strip()
    if result.get("project_conflicts") and not guide:
        return dict(considerations=[], decisions=[], connections=[], recipes=[], experiment=None)
    questions = []
    links = []
    proposals = []
    if goal and not alternatives and not result.get("game_choices"):
        for signal, decisions in _DECISIONS:
            if _matches(goal, signal):
                for avoid, topic, question, test in decisions:
                    if not _matches(veto, avoid):
                        questions.append(dict(topic=topic, question=question, test=test))
        # An edge may refer to a refused technique in its prose or via an alias.
        # In constrained turns leave the exact scope to the composition planner.
        if not veto:
            for key in dict.fromkeys(anchors):
                for edge in graph["nodes"].get(key, {}).get("links", []):
                    links.append({"source": key, **edge})
            links.sort(key=lambda e: e["type"] != "requires")
        if not focus:
            proposals = recipes.recommend(result["query"], rows, terms, games, limit=2)
            if blocked:
                proposals = [p for p in proposals if p["id"] not in blocked and not any(
                    {part.get("id"), _id(part["term"])} & unavailable_terms for part in p["components"])]
    notes = _advice(profile, goal, veto, scan) if profile else []
    if (not profile and _matches(goal, r"multiplayer|online|co op|network\w*|server\w*")
            and not _matches(veto, r"network\w*|multiplayer|server\w*")):
        notes.append("Replay a duplicate action after a delayed server reply. Verify a single authoritative result.")
    tests = [c["test"] for c in guide.get("choices", ()) if c["id"] in guide["recommended"]]
    tests.extend(p["tests"][0] for p in proposals)
    tests.extend(q["test"] for q in questions)
    if not tests:
        tests.extend(r["check"] for r in result.get("glossary", []) if r.get("check"))
    plan = None
    capture = None
    if scan.get("engine") == "godot":
        if _matches(goal, r"light (?:energy|intensity|brightness)|brightness of (?:the |a )?light"):
            capture = "light-energy"
            tests.insert(0, "Compare the same frame at two energy levels on one scene light. Check shadow detail.")
        elif _matches(goal, r"(?:2d camera|camera2d) zoom|zoom (?:on |of )?(?:the )?(?:2d camera|camera2d)"):
            capture = "camera-zoom"
            tests.insert(0, "Change only the active Camera2D zoom. Check whether the next obstacle stays in view.")
    if tests:
        plan = dict(baseline="Keep the original scene, save state, seed, camera and input sequence.",
                    variant="Change one setting in a disposable copy and replay the same sequence.",
                    check=tests[0], rollback="Discard the copy. Check the original state again.",
                    status="proposed")
        if capture:
            plan["capture"] = "game_preview.py"
            plan["property"] = capture
    return dict(considerations=notes, decisions=questions[:8], connections=links[:8],
                recipes=proposals, experiment=plan)


def markdown(result):
    info = result["discovery"]
    lines = []
    if profile := result.get("local_profile"):
        lines.append(f"## Project context · {profile['engine']} {profile['version'] or ''}".strip())
        for fact in profile["facts"][:6]:
            lines.append("- {key} = {value} ({kind}, {path}:{line})".format(**fact))
        lines.extend(profile["warnings"])
        snapshot = profile["memory"]
        if snapshot["entries"]:
            lines.append(f"Local notes at revision {snapshot['revision']} · "
                         + ", ".join(e["category"] + "/" + e["key"] for e in snapshot["entries"][:10]))
    lines.extend(info["considerations"])
    for q in info["decisions"][:3]:
        lines.append("- **{topic}** · {question} {test}".format(**q))
    for link in info["connections"][:2]:
        lines.append("- {source} → {target} ({type}) · {why}".format(**link))
    for proposal in info["recipes"][:1]:
        lines += ["", "## Proposed combination · " + proposal["title"],
                  " + ".join(c["term"] for c in proposal["components"]),
                  *proposal["interactions"], proposal["risks"][0]]
        for c in proposal["components"]:
            for ex in c["examples"]:
                lines.append("- " + c["term"] + " · [{game}]({url}) · {observation} ({locator})".format(**ex))
    if plan := info["experiment"]:
        lines += ["", "**Proposed comparison** · " + " ".join(plan[k] for k in
                                                           ("baseline", "variant", "check", "rollback"))]
    return lines


def experiment(root, baseline, variant, *, save=None, revision=None):
    snapshot = game_memory.read(root)
    report = diagnostics.compare(baseline, variant, fps=target(snapshot))
    if save is not None:
        if not report["paired"]:
            raise ValueError("No paired measurements to save.")
        record = dict(fps=report["baseline"]["fps"], matched=report["matched_trials"],
                      baseline_only=report["baseline_only"], variant_only=report["variant_only"],
                      deltas={name: {"pairs": item["n"], "unit": item["unit"],
                                    "mean" if "mean" in item else "median": item.get("mean", item["median"])}
                              for name, item in report["paired"].items()},
                      caveats=report["caveats"])
        for side in ("baseline", "variant"):
            data = report[side]
            record[side] = dict(invalid_attacks=data["invalid_attacks"], inputs=data["inputs"],
                                frames=data["frames"], caveats=data["caveats"])
        saved = game_memory.put(root, "experiment", save, record, revision=revision)
        report["saved_revision"] = saved["revision"]
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    commands.add_parser("inspect").add_argument("project")
    commands.add_parser("recipes").add_argument("id", nargs="?")
    compare = commands.add_parser("compare")
    for name in ("project", "baseline", "variant"):
        compare.add_argument(name)
    compare.add_argument("--save", metavar="KEY")
    compare.add_argument("--revision", type=int)
    args = parser.parse_args(argv)
    try:
        if args.action == "inspect":
            scan = project.inspect_project(args.project)
            output = dict(project=scan, local_profile=local_profile(args.project, scan))
        elif args.action == "recipes":
            terms, games = gamedev.load(gamedev.DATA_DIR)
            options = recipes.all_recipes(vocabulary.load(), terms, games)
            if args.id:
                output = next((item for item in options if item["id"] == args.id), None)
                if not output:
                    raise ValueError("Unknown recipe. List available IDs with studio.py recipes.")
            else:
                output = [{"id": r["id"], "title": r["title"]} for r in options]
        else:
            if (args.save is None) != (args.revision is None):
                parser.error("--save and --revision must be supplied together")
            output = experiment(args.project, diagnostics.load(args.baseline), diagnostics.load(args.variant),
                                save=args.save, revision=args.revision)
        print(json.dumps(output, indent=2, allow_nan=False))
    except (gamedev.DataError, ValueError, OSError) as error:
        parser.exit(1, f"Cannot complete {args.action}: {error}\n")


if __name__ == "__main__":
    sys.exit(main())
