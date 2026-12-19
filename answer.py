"""Explain a game idea using reviewed mechanics, game sources and tentative vocabulary."""
import argparse
import json
import re
import sys

import compose
import gamedev
import project
import vocabulary


def _option(t, games):
    return {"id": t["id"], "term": t["term"], "definition": t["definition"],
            "game_titles": [games[k]["title"] for k in t["examples"]],
            "reviewed": t["reviewed"], "has_plan": "plan" in t}


def _names(row):
    note = row.get("note", {})
    return map(gamedev._joined, (
        row["term"], row["request"], *note.get("aliases", []), *note.get("phrases", [])))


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


def answer(query, engine=None, path=None, *, catalog=None, folder=vocabulary.VOCABULARY_DIR):
    if catalog is None:
        terms, games = gamedev.load(gamedev.DATA_DIR)
        catalog = terms, games, gamedev.load_graph(gamedev.DATA_DIR, terms)
    terms, games, graph = catalog
    if graph is None:
        raise ValueError("Missing graph.")
    scan = project.inspect_project(path) if path else None
    if scan and scan["engine"] != "unknown":
        if engine and engine != scan["engine"]:
            raise ValueError("Engine override conflicts with the project markers.")
        engine = scan["engine"]
    index = gamedev.LookupIndex(terms, games)
    found = index.resolve(query)
    game_id = found["game"]
    by_id = {term["id"]: term for term in terms}
    result = dict(query=query, status="unknown", game=None, reviewed=[], choices=[], glossary=[],
                  candidates=[], brief=None, project=scan, engine=engine, warnings=[])
    if game_id:
        result.update(status="game", game=games[game_id],
                      choices=[_option(t, games) for t in found["suggestions"]])
        return result

    # Check literal technical names before accepting a fuzzy gameplay match.
    candidates, rows, exact = [], [], []
    remaining = query
    alternative = False
    if found["status"] != "exact" and not gamedev._phrase_owners(query, terms):
        try:
            rows = vocabulary.load(folder)
            # Keep authored descriptions intact, including "show the beam without a halo".
            raw = query.lower().replace("’", "'").strip()
            veto = compose.NEG.search(raw)
            positive = raw[:veto.start()] if veto else raw
            positive = re.sub(r"\s+(?:with|and|but)$", "", positive.rstrip(" ,"))
            positive = re.sub(r"^(?:how (?:do|can) i |should i use |please )?"
                              r"(?:make |add |show me |give me )?(?:a |an |the )?", "", positive)
            candidates = vocabulary.search_result(query, rows, terms, 3)["results"]
            exact = [r for r in candidates if gamedev._joined(query) in _names(r)]
            if not exact and positive and positive != raw:
                candidates = vocabulary.search_result(positive, rows, terms, 3)["results"]
                exact = [r for r in candidates if gamedev._joined(positive) in _names(r)]
            if exact:
                remaining = ""
            elif positive:
                reviewed_part, exact = _split_candidates(positive, rows, terms)
                if exact:
                    remaining = reviewed_part
                    alternative = bool(re.search(r"\b(?:or|versus|vs)\b", positive))
                    if remaining and veto and not alternative:
                        remaining += " " + raw[veto.start():]
        except gamedev.DataError:
            result["warnings"].append("Candidate lookup unavailable. Check the vocabulary files.")
    if exact:
        result.update(status="candidate", candidates=exact)
    if alternative:
        result.update(status="clarify", choices=[_option(by_id[k], games)
                      for k in sorted(gamedev._mentioned(remaining, terms))])
        result["warnings"].append("Which of these behaviors should take priority?")
        remaining = ""
    if remaining:
        brief = compose.compose(remaining, engine=engine, catalog=catalog, index=index)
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
                result["candidates"] = [r for r in candidates if "definition" in r and
                    len(words & gamedev._stems(r["request"])) >= 3]
        elif candidates:
            result["candidates"] = candidates
            result["status"] = "clarify"
        for key in selected:
            term = by_id[key]
            record = _option(term, games)
            record.update(tradeoff=term["tradeoff"], examples=gamedev._examples(term, games))
            if not record["examples"]:
                nearby = gamedev._neighbour_example(key, by_id, graph)
                if nearby:
                    link, other = nearby
                    record["related_example"] = {"term": other["term"], "why": link["why"],
                                                 "game": games[other["examples"][0]]}
            result["reviewed"].append(record)
    if result["candidates"] and scan and not result["reviewed"]:
        scan["guidance"] = project.media_guidance({item["kind"] for item in scan["evidence"]}) or [
            "Verify the active scene and project settings before testing this suggestion."]
    for row in result["candidates"]:
        url = row.get("note", {}).get("url", "")
        for host, source in (("dev.epicgames.com", "unreal"), ("docs.godotengine.org", "godot"),
                             ("docs.unity3d.com", "unity")):
            if engine and source != engine and host in url:
                result["warnings"].append(f"{row['term']} cites {source.title()} documentation. Verify equivalent controls in {engine.title()}.")
    hits = result["candidates"]
    result["glossary"] = [row for row in hits if "definition" in row]
    result["candidates"] = [row for row in hits if "definition" not in row]
    if result["status"] == "candidate" and result["glossary"]:
        result["status"] = "mixed" if result["candidates"] else "glossary"
    return result


def markdown(result):
    lines = ["# " + result["query"], *result["warnings"]]
    if game := result["game"]:
        lines += ["", f"## {game['title']}", game["observation"], game["url"]]
    for item in result["reviewed"]:
        lines += ["", "## " + item["term"], item["definition"], "Watch for — " + item["tradeoff"]]
        if not item["examples"]:
            lines.append("No direct game example on file.")
            if near := item.get("related_example"):
                g = near["game"]
                lines += [f"Related example only · {near['term']} in {g['title']} — {g['observation']}", g["url"]]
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
            lines += ["", "### " + row["term"], row["definition"],
                      "Try — " + row["implementation"], "Check — " + row["check"],
                      "Compare — " + row["related"]]
            if note := row.get("note"):
                lines += ["Technical note — " + note["definition"], "Try — " + note["try"],
                          "Check — " + note["check"]]
                if note["compare"]:
                    lines.append("Compare — " + ", ".join(note["compare"]))
                lines.append("Engine reference — " + note["url"])
    if result["candidates"]:
        lines += ["", "## Candidate suggestions · verify the fit before building"]
        for row in result["candidates"]:
            lines += ["", "### " + row["term"], row["request"]]
            if note := row.get("note"):
                lines += [note["definition"], "Try — " + note["try"], "Check — " + note["check"],
                          "Compare — " + ", ".join(note["compare"]), "Engine reference — " + note["url"]]
    if result["status"] == "unknown":
        lines.append("No close catalog match. Describe the trigger and the result you want to see or hear.")
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("query", type=gamedev._query)
    parser.add_argument("--engine", choices=gamedev.ENGINES)
    parser.add_argument("--project", metavar="PATH", help="Inspect a trusted local game without running it")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    try:
        result = answer(args.query, args.engine, args.project)
        print(json.dumps(result, indent=2) if args.json else markdown(result))
    except (gamedev.DataError, ValueError, OSError) as exc:
        parser.exit(1, f"Cannot build an answer: {exc}\n")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()
