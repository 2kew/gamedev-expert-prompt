"""Explain a game idea using reviewed mechanics, game sources and tentative vocabulary."""
import argparse
import json
import re
import sys

import compose
import intent
import engines
import gamedev
import project
import recipes
import profiles
import systems
import kit
import lessons
import inline_guide
import studio
import vocabulary


def _option(t, games):
    return {"id": t["id"], "term": t["term"], "definition": t["definition"],
            "game_titles": [games[k]["title"] for k in t["examples"]],
            "reviewed": t["reviewed"], "has_plan": "plan" in t}


def _names(row):
    note = row.get("note", {})
    return map(gamedev._joined, (
        row["term"], row["request"], *note.get("aliases", []), *note.get("phrases", [])))


def _game_rows(rows, titles):
    names = set(map(gamedev._joined, titles))
    result = []
    for row in rows:
        matching = [e for e in row.get("examples", []) if gamedev._joined(e["game"]) in names]
        if matching:
            # Retain comparisons for small sets. For paged terms show only the
            # requested game, so navigation never drops a hit or shifts offsets.
            if len(row["examples"]) <= 6:
                matching += [e for e in row["examples"] if gamedev._joined(e["game"]) not in names]
            result.append({**row, "examples": matching})
    return result


def _glossary_hits(query, glossary):
    candidates = glossary.search(query, 3)["results"]
    name = gamedev._joined(query)
    exact = [row for row in candidates if name in _names(row)]
    return candidates, exact


def _profile_glossary(query, glossary, profile):
    """Rank topics as usual, then scope the original observations before paging."""
    if glossary is None:
        return []
    if title := glossary.title(query):
        rows = glossary.by_game[gamedev._joined(title)]
    else:
        hits = glossary.search(query, 3)["results"]
        rows = [glossary.records[glossary.positions[hit["term"]]]["row"] for hit in hits]
    listing = f"https://store.steampowered.com/app/{profile['appid']}/" if profile.get("appid") else None
    title_key = gamedev._joined(profile["game"])
    relevant = []
    for row in rows:
        examples = [e for e in row.get("examples", ()) if e["url"] == listing or (
            (not listing or not e["url"].startswith("https://store.steampowered.com/app/"))
            and gamedev._joined(e["game"]) == title_key)]
        if examples:
            scoped = dict(row, examples=examples, example_count=len(examples),
                          example_offset=0, next_offset=None)
            relevant.append(vocabulary.example_page(scoped, query))
    return relevant


def _requests_design(query):
    """Distinguish a reference game in an implementation request from an explanation."""
    if systems.refuses_code(query):
        query = systems._NO_CODE.sub("", systems._normalize(query))
    return bool(re.search(
        r"\b(?:(?:how (?:do|can|should|would|could) (?:i|we|you)|how to|and|then|please|help me) "
        r"(?:design|build|make|add|implement|code|create|prototype|adapt|develop|recreate|simulate)|"
        r"in (?:my|our) (?:game|project)|write (?:me )?(?:a |the )?(?:code|script|plan)|"
        r"implementation plan|design brief|(?:show|give) me (?:the )?code)\b", query, re.I))


def _design_query(query, games, profile):
    """Keep reference titles such as Hollow Knight out of mechanic selection."""
    if profile:
        # A trailing request for code and its reference title add no actions.
        query = re.sub(r"\s+and (?:give|show) me (?:the )?code[.!?]*$", "", query, flags=re.I)
        for title in (profile["game"], *profile.get("aliases", ())):
            match = re.search(r"\s+(?:like\s+)?(?:in|from)\s+" + re.escape(title) + r"[.!?]*$", query, re.I)
            if match:
                return query[:match.start()]
    match = re.search(r"\s+like\s+(?:(?:in|from)\s+)?([^?!.;,]+)", query, re.I)
    if not match:
        return query
    name = gamedev._joined(match[1])
    names = [profile["game"], *profile.get("aliases", ())] if profile else ()
    if name in map(gamedev._joined, names) or any(
            name in map(gamedev._joined, gamedev._game_names(key, game)) for key, game in games.items()):
        return query[:match.start()] + query[match.end():]
    return query


def _ambiguous_games(query, rows):
    """Only ask about competing game mentions, never partial title search results."""
    if not re.search(r"\b(?:what|why|how|explain|analy[sz]e|describe|compare|versus|vs|or)\b", query, re.I):
        return []
    titles = []
    for _, row, hit in profiles._matches(query, rows):
        if hit:
            first, last, alias = hit
            if first is not last or alias or not first[0].islower():
                titles.append(row["game"])
    return titles if len(titles) > 1 else []


def _descriptive_match(words, row):
    if "definition" not in row:
        return False
    if len(words & gamedev._stems(row["request"])) >= 3:
        return True
    # Preserve distinctive pairs in curated paraphrases, even with extra scene details.
    note = row.get("note", {})
    for phrase in [row["term"], *note.get("aliases", []), *note.get("phrases", [])]:
        overlap = words & gamedev._stems(phrase) - {"through", "behind", "add", "show"}
        if len(overlap) >= 2:
            return True
    return False


def _split_candidates(query, rows, terms):
    """Separate explicit technical requests only when their scope is unambiguous."""
    clauses = re.split(r"\s+(?:and|plus|with|or|versus|vs)\s+|[,;+]", query, flags=re.I)
    if (len(clauses) < 2 or compose.NEG.search(query.lower()) or compose.EXCEPTION.search(query.lower())
            or re.search(r"\b(?:never|don't|dont|remove|not)\b", query, re.I)):
        return query, []
    names = {name: row for row in vocabulary.unreviewed(rows, terms) for name in _names(row)}
    keep, matches = [], []
    for part in clauses:
        row = names.get(gamedev._joined(part))
        if row and not gamedev._phrase_owners(part, terms):
            if row not in matches:
                matches.append(row)
        else:
            keep.append(part.strip())
    return (" and ".join(keep), matches) if matches else (query, [])


def _with_engine_warnings(result):
    engine = result["engine"]
    design = result.get("intent")
    for row in result["candidates"] + result["glossary"]:
        url = row.get("note", {}).get("url", "")
        for host, source in (("dev.epicgames.com", "unreal"), ("docs.godotengine.org", "godot"),
                             ("docs.unity3d.com", "unity")):
            if engine and source != engine and host in url:
                result["warnings"].append(f"{row['term']} cites {source.title()} documentation. Verify equivalent controls in {engine.title()}.")
    result["glossary"] = [vocabulary.example_page(row, result["query"]) for row in result["glossary"]]
    concepts = [r["id"] for r in result["reviewed"]] + [r["term"] for r in result["glossary"]]
    if engine and concepts and not result["game"]:
        advice = engines.advise(engine, concepts, result["project"])
        if design:
            advice = [a for a in advice if intent.allows_lighting_advice(
                design, " ".join(a[k] for k in ("approach", "pitfall", "performance", "check")))]
        result["engine_guidance"] = advice
    return result


def _design_glossary(row, design):
    """Keep the catalog intact when a general suggestion conflicts with this design."""
    row = row.copy()
    if row["term"] == "Light shafts" and "Volumetric lighting" in design["excluded_terms"]:
        # The usual implementation and comparison both describe volume marching.
        row.pop("implementation")
        row.pop("related")
    elif row["related"] in design["excluded_terms"]:
        row.pop("related")
    if note := row.get("note"):
        if not intent.allows_lighting_advice(design, note["try"]):
            row.pop("note")
        else:
            row["note"] = dict(note, compare=[n for n in note["compare"] if n not in design["excluded_terms"]])
    return row


def _intent_answer(result, design, rows, catalog, index):
    """Use only positive selections. The original wording stays in the brief."""
    terms, games, _ = catalog
    query = result["query"]
    lookup = {row["term"]: row for row in rows}
    result.update(intent=design, status="clarify" if design["questions"] else "proposal",
                  glossary=[_design_glossary(lookup[name], design) for name in design["terms"]])
    ids = design["mechanics"]
    if ids:
        seed = "land heavily without losing speed" if design["landing_mode"] == "pose" else ids[0]
        brief = compose.compose(seed, include=ids, exclude=design["excluded_mechanics"],
                                engine=result["engine"], catalog=catalog, index=index)
        brief["query"] = query
        brief.pop("project")
        brief["questions"] = list(dict.fromkeys(design["questions"] + brief["questions"]))
        if brief["questions"] and brief["status"] == "proposal":
            brief["status"] = "clarify"
        result.update(status=brief["status"], brief=brief)
        for c in brief["components"]:
            if c["selected"] and c["id"] in design["component_overrides"]:
                c.update(design["component_overrides"][c["id"]])
        for t in terms:
            if t["id"] in brief["selected"]:
                result["reviewed"].append({**_option(t, games), "tradeoff": t["tradeoff"],
                                           "examples": gamedev._examples(t, games)})
    return _with_engine_warnings(result)


def _explain_design(design):
    lines = ["", "## Design choices"]
    for key, label in (("requirements", "Goal"), ("exceptions", "Exception"),
                       ("exclusions", "Keep out"), ("assumptions", "Assumption"),
                       ("questions", "Open question")):
        lines.extend(f"- {label} — {value}" for value in design[key])
    for option in design["options"]:
        lines += ["", "### " + option["title"], option["approach"], "Tradeoff — " + option["tradeoff"]]
    if design["checks"]:
        lines += ["", "### Test the result", *("- " + test for test in design["checks"])]
    return lines


# Rules whose IDs differ from the system name. A rule implements one operation,
# not the entire proposed system. Conditional rules are selected by contract below.
_SYSTEM_RULES = {
    "inventory": ("inventory-management", "inventory-reservation"),
    "farming": ("soil-moisture", "crop-growth", "harvest-yield"),
    "production": ("production-chain",),
    "market": ("supply-and-demand",),
    "crafting": ("crafting-queue",),
    "loot": ("loot-table",),
    "waves": ("wave-spawning", "spawn-budget"),
    "deck": ("hand-limit", "reshuffle"),
    "turns": ("action-points",),
    "quest": ("quest-prerequisite",),
    "noise": ("noise-propagation",),
    "sight": ("vision-cone",),
    "sound": ("audio-occlusion",),
    "captions": ("caption-priority",),
    "music": ("music-quantization",),
    "scent": ("scent-trail",),
    "investigation": ("investigation",),
}


def _implementation_ids(result):
    design = result.get("architecture", {})
    brief = result["brief"] or {}
    if (result["status"] not in {"proposal", "glossary"} or result["choices"]
            or brief.get("questions") or brief.get("conflicts") or design.get("questions")
            or design.get("conflicts") or design.get("exceptions")
            or systems.refuses_code(result["query"])):
        return []
    ids = []
    for entry in result["reviewed"] + result["glossary"]:
        hits = kit.find(entry.get("id", entry["term"]), limit=1)
        if hits and gamedev._joined(hits[0]["id"]) == gamedev._joined(entry["term"]):
            ids.append(hits[0]["id"])
    edges = {(e["source"], e["target"]): e for e in design.get("interactions", ())}
    for part in design.get("mechanisms", ()):
        key = part["id"]
        if key in _SYSTEM_RULES:
            ids.extend(_SYSTEM_RULES[key])
        elif not part["inferred"] and not key.startswith("glossary:"):
            hits = kit.find(key, limit=1)
            if hits and hits[0]["id"] == key:
                ids.append(key)
    if ("scent", "memory") in edges:
        ids.append("scent-memory")
    if ("bait", "decision") in edges:
        ids.append("lure-selection")
    if "shelter" in edges.get(("weather", "scent"), {}).get("rule", ""):
        ids.append("rain-washout")
    if ("sound", "captions") in edges:
        ids.append("caption-direction")
    excluded = set(brief.get("excluded", ()))
    # A helper can cover only part of a broader system (e.g. crop growth).
    # Preserve narrower vetoes even when the architecture supersedes the brief.
    fragments = systems.scope(systems._normalize(result["query"]))[1]
    blocked = {name for clause in fragments for name in gamedev._runs(clause)}
    return [key for key in dict.fromkeys(ids) if key not in excluded and gamedev._joined(key) not in blocked]


def answer(query, engine=None, path=None, *, catalog=None, folder=vocabulary.VOCABULARY_DIR,
           index=None, glossary=None, profile_rows=None, guide=False, pick=(), images=True, discover=False):
    """Combine catalog lookup with scoped system designs, profiles and reusable rules."""
    if catalog is None:
        terms, games = gamedev.load(gamedev.DATA_DIR)
        catalog = terms, games, gamedev.load_graph(gamedev.DATA_DIR, terms)
    terms, games, graph = catalog
    index = index or gamedev.LookupIndex(terms, games)
    if glossary is None:
        try:
            glossary = vocabulary.GlossaryIndex(vocabulary.load(folder), terms)
        except gamedev.DataError:
            pass  # The mechanics-only answer is still available.
    profile_warning = False
    if profile_rows is None and folder == vocabulary.VOCABULARY_DIR:
        try:
            profile_rows = profiles.load()
        except (OSError, ValueError):
            profile_warning = True
    profile = profiles.identify(query, profile_rows) if profile_rows else None
    designing = _requests_design(query)
    ambiguous = (_ambiguous_games(query, profile_rows)
                 if profile_rows and not profile and not designing else [])
    goal = _design_query(query, games, profile) if designing else query
    if not (profile or ambiguous):
        goal = recipes.normalize_constraints(goal)
    # The bare name is also a catalog game. Only disambiguate it in the
    # explicit feature-exploration interface, leaving game lookups unchanged.
    if (guide or pick) and goal.strip().casefold() == "reflections":
        goal = "surface reflections"
    result = _answer(goal, engine, path, catalog, index, glossary,
                     profile if not designing else None, ambiguous)
    result["query"] = query
    if result["brief"]:
        result["brief"]["query"] = query
    if profile_warning:
        result["warnings"].append("Game profiles are unavailable. Check the installed data.")
    if profile:
        result["profile"] = profile
    # Store listings include games whose names are also visual effects.
    # Scope capability questions to their listing before teaching the effect.
    if glossary is not None and not (designing or profile or ambiguous or result["game"]):
        subject = re.search(r"\b(?:does|did|will|can) (.+?) (?:support|have|offer|include|use|feature|run)\b",
                            query, re.I)
        if subject and (title := glossary.title(subject[1])):
            result.update(status="glossary", glossary=_profile_glossary(query, glossary, {"game": title}),
                          reviewed=[], candidates=[], choices=[], brief=None)
            if not result["glossary"]:
                result["warnings"].append("No matching game-specific observation was found for this behavior.")
            if pick:
                raise ValueError("Choose a feature before selecting an effect.")
            return result
    # A resolved mechanic still needs project checks even if a game shares its name.
    resolved_mechanic = result["status"] == "proposal" and result["reviewed"]
    if (ambiguous or result["status"] == "profile" or result["game"]
            or (not resolved_mechanic and not designing and glossary is not None and glossary.title(goal))):
        if pick:
            raise ValueError("Choose a feature before selecting an effect.")
        return result
    intent_data = result.get("intent", {})
    if (glossary is not None and not result["game"] and
            not any(intent_data.get(k) for k in ("exclusions", "exceptions", "questions", "excluded_terms"))):
        design = systems.design(lessons.normalize_atmosphere(goal), glossary.rows, terms, graph, games)
        if ((design["specialized"] and (design["compound"] or design["exceptions"] or
                                       (design["exclusions"] and not result["glossary"])))
                or design["conflicts"]):
            design["query"] = query
            result["architecture"] = design
            # A complete system design can beat an incidental fuzzy match
            # such as matching "add" and "rain" to ambient sound effects.
            brief = result["brief"] or {}
            explicit = {p["id"] for p in design["mechanisms"] if not p["inferred"] and p["specialized"]}
            named_choices = {r["id"] for r in result["choices"]} & gamedev._mentioned_ids(goal, index._mentions)
            excluded = set(brief.get("excluded", ()))
            system_terms = {gamedev._joined(term) for m in systems.MECHANISMS.values() for term in m.terms}
            unrelated_veto = any(gamedev._joined(key) not in system_terms and key != "audio-ducking"
                                 for key in excluded)
            constrained = (brief.get("conflicts") or unrelated_veto or
                           (named_choices and re.search(r"\b(?:or|versus|vs)\b", goal, re.I)
                            and systems.scope(systems._normalize(goal))[3]))
            # Keep explicitly named reviewed actions alongside a resolved design.
            # Suggestions for system clauses already covered by that design are redundant.
            selected = set(brief.get("selected", ()))
            direct = {p["id"] for p in design["mechanisms"] if not p["inferred"]}
            if (unrelated_veto and not intent_data and design["status"] == "proposal"
                    and selected and selected <= direct and not brief["conflicts"] and not named_choices
                    and brief["choices"] and len(explicit) >= 2):
                brief.update(questions=[], choices=[], status="proposal")
                result.update(status="proposal", choices=[], candidates=[])
            elif (not constrained and not intent_data and (len(explicit) >= 2 or not result["reviewed"] or (
                    not design["unknowns"] and not gamedev._mentioned_ids(goal, index._mentions)
                    and not index._owners.get(gamedev._phrase_key(goal))))):
                result.update(status=design["status"], choices=[], brief=None, reviewed=[], glossary=[], candidates=[])
                result.pop("engine_guidance", None)
            elif design["conflicts"] or design["questions"]:
                result["status"] = "clarify"
    # Return a local teaching resource. A read-only lookup never opens a tab
    # or starts a process on the caller's or gateway operator's machine.
    lesson = lessons.recommend(goal)
    if lesson:
        blocked = set(intent_data.get("excluded_terms", ()))
        if "Volumetric fog" in blocked:
            blocked.add("Volumetric lighting")
        lesson["terms"] = [term for term in lesson["terms"] if term not in blocked]
        if lesson["terms"]:
            result["lesson"] = lesson
    rows = glossary.rows if glossary is not None else []
    blocked, preferred = set(), set()
    if path:
        result["local_profile"] = studio.local_profile(path, result["project"])
        blocked, preferred = studio.memory_rules(result["local_profile"])
    inline_guide.enrich(goal, result, rows, terms, games, pick=pick, images=images,
                        blocked=studio.unavailable(blocked, graph), preferred=preferred)
    if blocked:
        studio.reconcile(result, blocked, _implementation_ids(result))
    if path or discover:
        result["discovery"] = studio.discover(result, catalog, rows)
    if guide or pick:
        if "guidance" in result:
            # This is an exploration turn. It cannot authorize a build or resolve
            # conflicts in the separate implementation planner.
            turn = dict(query=query, status="guide", guidance=result["guidance"],
                        warnings=result["warnings"], engine=result["engine"])
            if result.get("project"):
                turn["project"] = result["project"]
            for key in ("local_profile", "discovery", "project_conflicts"):
                if key in result:
                    turn[key] = result[key]
            return turn
        return result
    if result["engine"]:
        ids = _implementation_ids(result)
        if ids or result.get("architecture"):
            result["implementations"] = [kit.show(key, result["engine"]) for key in ids]
    return result


def _answer(query, engine, path, catalog, index, glossary, profile=None, ambiguous=()):
    terms, games, graph = catalog
    if graph is None:
        raise ValueError("Missing graph.")
    scan = project.inspect_project(path) if path else None
    if scan and scan["engine"] != "unknown":
        if engine and engine != scan["engine"]:
            raise ValueError("Engine override conflicts with the project markers.")
        engine = scan["engine"]
    result = dict(query=query, status="unknown", game=None, reviewed=[], choices=[], glossary=[],
                  candidates=[], brief=None, project=scan, engine=engine, warnings=[])
    if ambiguous:
        result.update(status="clarify", game_choices=ambiguous)
        result["warnings"].append("Which game do you mean? " + " or ".join(ambiguous) + "?")
        return result
    found = index.resolve(query)
    game_id = found["game"]
    by_id = {term["id"]: term for term in terms}
    # Preserve direct game lookups, but a question can also resolve to a
    # catalog game after filler words are discarded (for example, "What is ...?").
    if profile and (not game_id or gamedev._joined(query) not in map(
            gamedev._joined, gamedev._game_names(game_id, games[game_id]))):
        result.update(status="profile", glossary=_profile_glossary(query, glossary, profile))
        return result
    if not game_id and (title_id := systems.game_question(query, games)):
        game = games[title_id]
        result.update(status="game", game=game)
        if glossary is not None:
            result["glossary"] = _profile_glossary(query, glossary, {"game": game["title"]})
        if not result["glossary"]:
            result["warnings"].append("No matching game-specific observation was found for this behavior.")
        return result
    if game_id:
        result.update(status="game", game=games[game_id],
                      choices=[_option(t, games) for t in found["suggestions"]])
        if glossary is not None:
            rows = glossary.visible
            # Aliases can also be the name of a different edition or an earlier game.
            canonical = games[game_id]["title"]
            title = glossary.title(query, canonical)
            result["glossary"] = _game_rows(rows, [title])
            if gamedev._joined(title) != gamedev._joined(canonical):
                result.update(status="glossary", game=None, choices=[])
        else:
            result["warnings"].append("Glossary lookup unavailable. Check the vocabulary files.")
        return _with_engine_warnings(result)

    # Check literal technical names before accepting a fuzzy gameplay match.
    candidates, rows, exact = [], [], []
    # A request to remove visual fog must never turn into a fuzzy match
    # for the unrelated Fog of war mechanic.
    remaining = lessons.normalize_methods(lessons.normalize_atmosphere(query))
    if remaining != query:
        query = remaining
        found = index.resolve(query)
    alternative = False
    excluded = []
    if found["status"] != "exact" and not gamedev._phrase_owners(query, terms):
        if glossary is not None:
            rows = glossary.rows
        else:
            result["warnings"].append("Candidate lookup unavailable. Check the vocabulary files.")
        design = intent.analyze(query, rows, terms)
        if design["matched"]:
            return _intent_answer(result, design, rows, catalog, index)
        # A later instruction may end a veto list. Use the same boundaries as compose
        # before carrying inferred exclusions from the intent interpreter into it.
        wanted, _, _, _ = systems.scope(systems._normalize(query))
        positive_ids = gamedev._mentioned_ids(" ".join(wanted), index._mentions)
        excluded = [key for key in design["excluded_mechanics"] if key not in positive_ids]
        if rows:
            # Keep authored descriptions intact, including "show the beam without a halo".
            raw = query.lower().replace("’", "'").strip()
            veto = compose.NEG.search(raw)
            positive = raw[:veto.start()] if veto else raw
            positive = re.sub(r"\s+(?:with|and|but)$", "", positive.rstrip(" ,"))
            positive = re.sub(r"^(?:how (?:do|can) i |should i use |please )?"
                              r"(?:make |add |show me |give me )?(?:a |an |the )?", "", positive)
            candidates, exact = _glossary_hits(query, glossary)
            # Exact title queries should enumerate the entire game, even above the
            # fuzzy suggestion limit. Preserve an identically named concept too.
            if title := glossary.title(query):
                exact.extend(r for r in _game_rows(rows, [title]) if r not in exact)
            if not exact and positive and positive != raw:
                candidates, exact = _glossary_hits(positive, glossary)
            if exact:
                remaining = ""
            elif positive:
                reviewed_part, exact = _split_candidates(positive, rows, terms)
                if exact:
                    remaining = reviewed_part
                    alternative = bool(re.search(r"\b(?:or|versus|vs)\b", positive))
                    if remaining and veto and not alternative:
                        remaining += " " + raw[veto.start():]
    # A fuzzy mechanic can score well by collecting words from unrelated
    # phrases. Prefer a single, more specific glossary description.
    if (not exact and found["status"] == "match" and candidates and
            not compose.NEG.search(query.lower()) and not gamedev._mentioned(query, terms)):
        words = gamedev._stems(query) - gamedev.WEAK_STEMS
        best = max((len(words & gamedev._stems(phrase))
                    for phrase in found["term"]["phrases"]), default=0)
        specific = [r for r in candidates if "definition" in r and
                    len(words & gamedev._stems(r["request"])) >= max(3, best + 1)]
        if not specific and len(words) == 2 and best < 2:
            # A two-word technical phrase beats a mechanic matching one word,
            # even when the request reverses the order of that phrase.
            specific = [row for row in candidates if _descriptive_match(words, row)]
        if len(specific) == 1:
            exact = specific
            remaining = ""
    if exact:
        result.update(status="candidate", candidates=exact)
    if alternative:
        result.update(status="clarify", choices=[_option(by_id[k], games)
                      for k in sorted(gamedev._mentioned(remaining, terms))])
        result["warnings"].append("Which of these behaviors should take priority?")
        remaining = ""
    if remaining:
        brief = compose.compose(remaining, exclude=excluded, engine=engine, catalog=catalog, index=index)
        brief["query"] = query
        brief.pop("project")
        selected = brief["selected"]
        result["choices"] = [_option(by_id[k], games) for k in brief["choices"]]
        deliberate = compose.NEGATIVE_START.match(remaining.strip().lower().replace("’", "'"))
        if selected or result["choices"] or brief["conflicts"] or brief["excluded"] or deliberate or exact:
            result.update(status=brief["status"], brief=brief)
            # Two weak gameplay matches shouldn't hide a distinctive vocabulary request.
            if (not selected and not exact and not deliberate and not brief["excluded"]
                    and not brief["conflicts"] and not gamedev._mentioned(remaining, terms)
                    and not compose.NEG.search(remaining.lower())):
                words = gamedev._stems(remaining) - gamedev.STOPWORDS
                result["candidates"] = [r for r in candidates if _descriptive_match(words, r)]
                if result["candidates"]:
                    result.update(status="glossary", choices=[], brief=None)
        elif candidates:
            result["candidates"] = candidates
            result["status"] = ("glossary" if len(candidates) == 1 and
                                _descriptive_match(gamedev._stems(remaining), candidates[0])
                                else "clarify")
        for key in selected:
            term = by_id[key]
            record = _option(term, games)
            record.update(tradeoff=term["tradeoff"], examples=gamedev._examples(term, games))
            if not record["examples"]:
                nearby = gamedev._neighbour_example(key, by_id, graph)
                if nearby:
                    link, other = nearby
                    record["related_example"] = {"term": other["term"], "why": link["why"],
                                                 "game": gamedev._example(other, games, other["examples"][0])}
            result["reviewed"].append(record)
    if result["candidates"] and scan and not result["reviewed"]:
        scan["guidance"] = project.media_guidance({item["kind"] for item in scan["evidence"]}) or [
            "Verify the active scene and project settings before testing this suggestion."]
    hits = result["candidates"]
    result["glossary"] = [row for row in hits if "definition" in row]
    if result["reviewed"]:
        if not rows:
            if glossary is not None:
                rows = glossary.rows
            else:
                if not result["warnings"]:
                    result["warnings"].append("Glossary lookup unavailable. Check the vocabulary files.")
        selected_names = {gamedev._joined(n) for r in result["reviewed"]
                          for n in gamedev._names(by_id[r["id"]])}
        for row in rows:
            if (row.get("examples") and gamedev._joined(row["term"]) in selected_names
                    and row not in result["glossary"]):
                result["glossary"].append(row)
    result["candidates"] = [row for row in hits if "definition" not in row]
    if result["status"] == "candidate" and result["glossary"]:
        result["status"] = "mixed" if result["candidates"] else "glossary"
    return _with_engine_warnings(result)


def markdown(result):
    lines = ["# " + result["query"], *result["warnings"]]
    extra = studio.markdown(result) if "discovery" in result else []
    if guidance := result.get("guidance"):
        lines += ["", inline_guide.markdown(guidance)]
        if result["status"] == "guide":
            return "\n".join(lines + extra)
    lines += extra
    if lesson := result.get("lesson"):
        lines += ["", f"## [See {lesson['title']}]({lesson['path']})",
                  lesson["why"], lesson["try"], "Terms to explore — " + ", ".join(lesson["terms"])]
    if profile := result.get("profile"):
        lines += ["", "## " + profile["game"], profile["decision"], profile["scope"]]
        for fact in profile["facts"]:
            lines += [f"- {fact['term']} — {fact['observation']}", f"  {fact['locator']} · <{fact['url']}>"]
        lines += ["", *profile["analysis"]]
        if profile["unknown"]:
            lines += ["Unknown areas include " + ", ".join(profile["unknown"]) + "."]
    if "architecture" in result:
        lines += ["", systems.markdown(result["architecture"])]
    if "intent" in result:
        lines.extend(_explain_design(result["intent"]))
    if game := result["game"]:
        lines += ["", f"## {game['title']}", game["observation"], game["url"]]
        if "locator" in game or "kind" in game:
            lines.append(gamedev._source_note(game))
    for item in result["reviewed"]:
        lines += ["", "## " + item["term"], item["definition"], "Watch for — " + item["tradeoff"]]
        if not item["examples"]:
            lines.append("No direct game example on file.")
            if near := item.get("related_example"):
                g = near["game"]
                lines += [f"Related example only · {near['term']} in {g['title']} — {g['observation']}", g["url"]]
                if "locator" in g or "kind" in g:
                    lines.append(gamedev._source_note(g))
    if result["choices"]:
        lines += ["", "## Which part do you mean?"]
        lines += [f"- {item['term']} — {item['definition']}" for item in result["choices"]]
    if result["brief"]:
        lines += ["", compose.markdown({**result["brief"], "project": result["project"]})]
    elif scan := result["project"]:
        lines += ["", "## Local project · " + scan["engine"]]
        lines.extend("- {path}:{line} — {detail}".format(**item) for item in scan["evidence"])
        lines += scan["guidance"] + scan["warnings"]
    if result["glossary"]:
        lines += ["", "## Game development glossary"]
        for row in result["glossary"]:
            lines += ["", "### " + row["term"], row["definition"]]
            if row.get("implementation"):
                lines.append("Try — " + row["implementation"])
            lines.append("Check — " + row["check"])
            if row.get("related"):
                lines.append("Compare — " + row["related"])
            if note := row.get("note"):
                lines += ["Technical note — " + note["definition"], "Try — " + note["try"],
                          "Check — " + note["check"]]
                if note["compare"]:
                    lines.append("Compare — " + ", ".join(note["compare"]))
                lines.append("Engine reference — " + note["url"])
            for e in row.get("examples", []):
                lines += ["", f"- {e['game']} ({e['kind']}) — {e['observation']}",
                          f"  {e['locator']} · reviewed {e['reviewed']} · <{e['url']}>"]
            if row.get("next_offset"):
                lines.append(f"{row['example_count']} examples in all. Look up {row['term']} with the vocabulary tool and example_offset={row['next_offset']}.")
    if result["candidates"]:
        lines += ["", "## Candidate suggestions · verify the fit before building"]
        for row in result["candidates"]:
            lines += ["", "### " + row["term"], row["request"]]
            if note := row.get("note"):
                lines += [note["definition"], "Try — " + note["try"], "Check — " + note["check"],
                          "Compare — " + ", ".join(note["compare"]), "Engine reference — " + note["url"]]
    for advice in result.get("engine_guidance", []):
        lines += ["", "## " + advice["engine"].title() + " · " + advice["domain"],
                  ", ".join(advice["components"]), advice["approach"],
                  "Watch for — " + advice["pitfall"], "Performance — " + advice["performance"],
                  "Check — " + advice["check"], advice["url"]]
    for rule in result.get("implementations", []):
        lines += ["", "## " + rule["filename"], rule["integration"], "~~~" + rule["language"],
                  rule["code"], "~~~", rule["tuning"]]
    if result["status"] == "unknown":
        lines.append("No close catalog match. Describe the trigger and the result you want to see or hear.")
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("query", type=gamedev._query)
    parser.add_argument("--engine", choices=gamedev.ENGINES)
    parser.add_argument("--project", metavar="PATH", help="Inspect a trusted local game without running it")
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--guide", action="store_true", help="Show the decision and comparisons before implementation")
    parser.add_argument("--discover", action="store_true", help="Include interactions, design recipes and a proposed comparison")
    parser.add_argument("--pick", action="append", default=[], help="Focus on a choice number or ID. Repeat for several.")
    parser.add_argument("--text-only", action="store_true", help="Omit illustrations and game image links")
    args = parser.parse_args()
    try:
        result = answer(args.query, args.engine, args.project, guide=args.guide,
                        pick=args.pick, images=not args.text_only, discover=args.discover)
        print(json.dumps(result, indent=2) if args.json else markdown(result))
    except (gamedev.DataError, ValueError, OSError) as exc:
        parser.exit(1, f"Cannot build an answer: {exc}\n")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()
