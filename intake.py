"""Convert source observations and engineering notes into one private proposal."""
import argparse
import json
import sys
from pathlib import Path

import gamedev
import proposals
import research

ROOT = Path(__file__).resolve().parent


def _fields(record, required, optional=()):
    required = set(required.split())
    if not isinstance(record, dict) or not required <= record.keys() <= required.union(optional):
        raise ValueError("Expected fields: " + ", ".join(sorted(required)))


def compile_draft(document, files):
    """Never infer a game example from overlapping words or a research assignment."""
    _fields(document, "summary observations concepts")
    terms, games = proposals._load_files(files)
    existing = {t["id"]: t["term"] for t in terms}
    observations, concepts = document["observations"], document["concepts"]
    if not isinstance(observations, list) or not observations or not isinstance(concepts, dict):
        raise ValueError("Supply one or more observations and a concepts object.")
    names = dict(existing)
    for key, record in concepts.items():
        _fields(record, "term phrases definition implementation tradeoff links techniques tests",
                ("aliases", "plan"))
        if key in existing or not gamedev._is_text(record["term"]):
            raise ValueError(f"Supply a new concept name and ID for {key}.")
        names[key] = record["term"]
    out = {"summary": document["summary"], "terms": [], "nodes": {}, "games": {},
           "extend": {}, "evidence": []}
    examples = {key: [] for key in concepts}
    for obs in observations:
        _fields(obs, "id title url date section observation illustrates", ("aliases",))
        key, ids = obs["id"], obs["illustrates"]
        if (not all(gamedev._is_text(obs[field]) for field in
                    ("id", "title", "url", "date", "section", "observation"))
                or not isinstance(ids, list) or not ids or not all(gamedev._is_text(i) for i in ids)):
            raise ValueError("Each observation needs a game, source, date, section, claim and term IDs.")
        if key in games or key in out["games"] or len(set(ids)) != len(ids):
            raise ValueError(f"Duplicate game or repeated example for {key}.")
        out["games"][key] = dict(title=obs["title"], reviewed=obs["date"], url=obs["url"],
                                 observation=obs["observation"], aliases=obs.get("aliases", []))
        for term in ids:
            if term not in names:
                raise ValueError(f"Unknown concept {term}.")
            if term in existing:
                out["extend"].setdefault(term, {"examples": []})["examples"].append(key)
            else:
                examples[term].append(key)
        description = ", ".join(names[i] for i in ids)
        out["evidence"].append({"url": obs["url"], "supports":
            f"{obs['title']} ({obs['date']}, {obs['section']}) — {description}. {obs['observation']}"})
    for key, concept in concepts.items():
        if not examples[key]:
            raise ValueError(f"Missing game evidence for {key}.")
        term = dict(concept)
        links = term.pop("links")
        if (not isinstance(links, list) or not links or
                not all(isinstance(row, list) and len(row) == 3 and
                        all(gamedev._is_text(s) for s in row) for row in links)):
            raise ValueError(f"Expected [type, target, reason] links for {key}.")
        if not isinstance(term["phrases"], list) or not term["phrases"]:
            raise ValueError(f"Missing player wording for {key}.")
        out["nodes"][key] = dict(intent=term["phrases"][0], tests=term.pop("tests"),
                                 techniques=term.pop("techniques"), links=[
                                     dict(type=kind, target=target, why=why) for kind, target, why in links])
        term.setdefault("aliases", [])
        term.update(id=key, related=list(dict.fromkeys(row[1] for row in links)), examples=examples[key],
                    reviewed=max(out["games"][k]["reviewed"] for k in examples[key]))
        out["terms"].append(term)
    raw = proposals._dump(out, b"")
    if len(raw) > research.MAX_FILE_BYTES:
        raise ValueError("Split this proposal into smaller review units.")
    proposals._validate(raw, files)
    return raw


def stage(root, name, save):
    if not gamedev.KEBAB.fullmatch(name) or len(name) > research.MAX_NAME:
        raise ValueError("Supply a short lowercase slug.")
    path = research._folder(root, "runs") / f"{name}.json"
    if (path.resolve() != path or not path.is_file() or path.stat().st_nlink != 1
            or path.stat().st_size > research.MAX_FILE_BYTES):
        raise ValueError("Expected a regular local observations file up to 1 MB.")
    files = proposals._snapshot(root / "data")
    source = proposals._parse(path.read_bytes(), path.name)
    raw = compile_draft(source, files)
    target = research._folder(root, "proposals") / path.name
    if save:
        target.parent.mkdir(parents=True, exist_ok=True)
        with proposals._locked(target.parent, ".reviews.lock"):
            if target.exists() or proposals._review_path(target).exists():
                raise ValueError("Existing proposal or review. Never overwrite it.")
            proposals._check_rejected_copy(target, raw)
            incoming = json.loads(raw)
            game_names = research._draft_games(incoming)
            new_names = {gamedev._joined(n) for t in incoming["terms"] for n in gamedev._names(t)}
            for other in target.parent.glob("*.json"):
                if other.name.endswith(".review.json"):
                    continue
                review = research._read_object(proposals._review_path(other))
                if (review and review.get("verdict") == "reject" and other.resolve() == other
                        and other.is_file() and other.stat().st_nlink == 1
                        and other.stat().st_size <= research.MAX_FILE_BYTES
                        and review.get("proposal_sha256") == proposals._sha256(other.read_bytes())):
                    continue  # Identical copies were already refused. Allow a corrected version.
                found = research._read_object(other)
                if not found:
                    raise ValueError("Resolve the unreadable proposal before staging.")
                _, valid, terms = research._draft_names(found)
                if not valid:
                    raise ValueError(f"Check malformed draft {other.name}.")
                if game_names & research._draft_games(found) or new_names & terms:
                    raise ValueError(f"Check overlapping names in {other.name}.")
            proposals._write_new(target, raw)
    return {"staged": save, "file": target.name, "games": len(source["observations"]),
            "new_terms": len(source["concepts"]), "proposal_sha256": proposals._sha256(raw),
            "data_sha256": proposals._data_digest(files)}


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("name", help="Read .local/runs/NAME.json")
    parser.add_argument("--stage", action="store_true", help="Create .local/proposals/NAME.json")
    args = parser.parse_args()
    try:
        print(json.dumps(stage(ROOT, args.name, args.stage), indent=2))
    except (gamedev.DataError, OSError, ValueError, RuntimeError, research.Refused) as error:
        parser.exit(1, f"Cannot prepare draft: {error}\n")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()
