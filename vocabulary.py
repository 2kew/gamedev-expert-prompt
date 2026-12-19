#!/usr/bin/env python3
"""Look up editorial glossary entries and any remaining candidate names.

    python vocabulary.py check
    python vocabulary.py search "keep both feet on the stairs" --limit 3 --json

Reads vocabulary/*.md except README.md, optional vocabulary/notes.json, and the reviewed
names in data/ so that a term added to the catalog is no longer offered here. Works offline.

Exit codes: 0 success, 1 missing or malformed files, 2 bad usage.
"""

import argparse
import re
import stat
import sys
from pathlib import Path

import gamedev
import semantic

VOCABULARY_DIR = Path(__file__).resolve().parent / "vocabulary"
HEADER = "| Term | What someone might ask for |"
WARNING = "Baseline suggestions only. Check the fit before building."
DIVIDER = "| --- | --- |"
GLOSSARY = "Reviewed glossary. Implementation ideas and checks are suggestions for your project."
FULL_HEADER = HEADER + " Meaning | One way to build it | How to check | Compare |"
FULL_DIVIDER = DIVIDER + " --- | --- | --- | --- |"
# "A*" is a real name, so a single asterisk is allowed.
MARKUP = re.compile(r"`|\*\*|\]\(|</?[A-Za-z][^>]*>")
NOTE_TEXT = ("definition", "try", "check", "url")
NOTE_LISTS = {"aliases": 0, "phrases": 1, "compare": 0}


def _local_file(path, problems, optional=False):
    """Keep vocabulary reads, including offline research, on local regular files."""
    try:
        info = path.lstat()
    except FileNotFoundError:
        if not optional:
            problems.append(f"{path}: file not found")
        return False
    except OSError as error:
        problems.append(f"{path}: cannot read: {error}")
        return False
    if (
        not stat.S_ISREG(info.st_mode)
        or info.st_nlink > 1
        or getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
    ):
        problems.append(f"{path}: expected a regular file without links")
        return False
    return True


def _attach_notes(folder, rows, problems):
    path = folder / "notes.json"
    if not _local_file(path, problems, optional=True):
        return
    source = f"{folder.name}/{path.name}"
    by_term = {row["term"]: row for row in rows}
    for term, note in gamedev._read_json(path, source, dict, problems).items():
        where = f"{source}: {term!r}"
        if term not in by_term:
            problems.append(f"{where}: unknown baseline term")
            continue
        if not isinstance(note, dict):
            problems.append(f"{where}: must be a JSON object")
            continue
        for key in sorted(set(note).difference(NOTE_TEXT, NOTE_LISTS)):
            problems.append(f"{where}: unknown field {key!r}")
        gamedev._check_text(note, NOTE_TEXT, where, problems)
        text = [note[field] for field in NOTE_TEXT if gamedev._is_text(note.get(field))]
        for value in gamedev._repeated(text):
            problems.append(f"{where}: repeats {value!r}")
        for field, minimum in NOTE_LISTS.items():
            gamedev._check_list(note, field, minimum, where, problems)
            if field in ("aliases", "phrases") and isinstance(note.get(field), list):
                for value in note[field]:
                    if gamedev._is_text(value) and not gamedev._joined(value):
                        problems.append(f"{where}: {field} must include a letter or digit")
        if gamedev._is_text(note.get("url")) and not gamedev._is_https(note["url"]):
            problems.append(f"{where}: 'url' must be a valid https:// address")
        if isinstance(note.get("compare"), list):
            for other in note["compare"]:
                if other == term:
                    problems.append(f"{where}: cannot compare a term to itself")
                elif gamedev._is_text(other) and other not in by_term:
                    problems.append(f"{where}: unknown comparison term {other!r}")
        by_term[term]["note"] = note


def _read_row(line, where, problems, complete=False):
    cells = [cell.strip() for cell in line.split("|")]
    if len(cells) != (8 if complete else 4) or cells[0] or cells[-1]:
        problems.append(f"{where}: " + ("expected six glossary fields" if complete
                                        else "a row must look like '| term | request |'"))
    elif any(not value for value in cells[1:-1]):
        problems.append(f"{where}: the term and the request cannot be blank")
    elif not gamedev._joined(cells[1]):
        problems.append(f"{where}: the term must include a letter or digit")
    elif MARKUP.search(line):
        problems.append(f"{where}: use plain text without markup")
    else:
        row = {"term": cells[1], "request": cells[2]}
        if complete:
            if (len(set(cells[2:6])) != 4 or any(len(v.split()) < 4 for v in cells[3:6])
                    or any(not v.isprintable() for v in cells[1:-1])):
                problems.append(f"{where}: supply distinct, readable meaning, implementation and check")
            row.update(definition=cells[3], implementation=cells[4], check=cells[5], related=cells[6])
        return row
    return None


def _read_file(path, source, problems):
    """Yield (location, row) for each valid row of one file."""
    try:
        lines = path.read_text(encoding="utf-8-sig").splitlines()
    except (OSError, UnicodeError) as error:
        problems.append(f"{source}: cannot read: {error}")
        return
    title = intro = topic = None
    table = None  # Inside a table: "divider" when that line is due, then "rows".
    filled = {}  # Where each topic starts: whether its table has any rows.
    for number, line in enumerate(map(str.strip, lines), 1):
        where = f"{source}:{number}"
        heading = re.fullmatch(r"(#+)\s+(.+)", line)
        if not line:
            table = None
        elif title is None:
            title = line
            if not heading or heading[1] != "#":
                problems.append(f"{where}: the file must start with '# title'")
                intro = line
        elif heading and heading[1] == "##":
            topic, table = heading[2], None
            opened = where
            filled[opened] = False
            if len(filled) == 1 and intro not in (WARNING, GLOSSARY):
                problems.append(f"{where}: the baseline warning is missing. Expected: {WARNING}")
        elif topic is None:
            intro = line
            if line.startswith(("|", "#")):
                problems.append(f"{where}: expected a '## Topic' heading first")
        elif table is None:
            expected = FULL_HEADER if intro == GLOSSARY else HEADER
            if line == expected:
                table = "divider"
            else:
                problems.append(f"{where}: expected the table header '{expected}'")
                table = "rows"
        elif table == "divider":
            divider = FULL_DIVIDER if intro == GLOSSARY else DIVIDER
            if line != divider:
                problems.append(f"{where}: expected '{divider}' below the table header")
            table = "rows"
        else:
            filled[opened] = True
            if row := _read_row(line, where, problems, intro == GLOSSARY):
                yield where, {**row, "topic": topic, "source": source}
    if topic is None:
        problems.append(f"{source}: no '## Topic' heading found")
    problems += [f"{where}: the topic has no terms" for where, used in filled.items() if not used]


def load(folder=VOCABULARY_DIR):
    """Return every baseline row, or raise gamedev.DataError listing every problem."""
    folder = Path(folder)
    problems, rows, owners = [], [], {}
    paths = sorted(p for p in folder.glob("*.md") if p.name.casefold() != "readme.md")
    if not paths:
        problems.append(f"{folder.name}: no .md files found in {folder}")
    for path in paths:
        if not _local_file(path, problems):
            continue
        for where, row in _read_file(path, f"{folder.name}/{path.name}", problems):
            owner = owners.setdefault(gamedev._joined(row["term"]), where)
            if owner != where:
                problems.append(f"{where}: duplicate term {row['term']!r}, also at {owner}")
            rows.append(row)
    _attach_notes(folder, rows, problems)
    complete = {row["term"] for row in rows if "definition" in row}
    for row in rows:
        if "related" in row and (row["related"] == row["term"] or row["related"] not in complete):
            problems.append(f"{row['source']}: {row['term']}: compare a different glossary entry")
    if problems:
        raise gamedev.DataError(problems)
    return rows


def visible(rows, terms):
    """Hide duplicates when a glossary concept graduates to a full mechanic entry."""
    names = {gamedev._joined(name) for term in terms for name in gamedev._names(term)}
    return [row for row in rows if gamedev._joined(row["term"]) not in names]


# Kept for clients using the original function to filter duplicate names.
unreviewed = visible


def search_result(query, rows, terms, limit=5):
    """The JSON answer shared by this command and the MCP tool."""
    whole = gamedev._joined(query)
    exact, aliased, qualified, described, others = [], [], [], [], []
    for row in visible(rows, terms):
        note = row.get("note", {})
        aliases = note.get("aliases", [])
        phrases = [row["request"], *note.get("phrases", [])]
        if gamedev._joined(row["term"]) == whole:
            exact.append(row)
        elif whole in map(gamedev._joined, aliases):
            aliased.append(row)
        elif row["term"].endswith(")") and gamedev._joined(row["term"].partition(" (")[0]) == whole:
            qualified.append(row)
        else:
            # Keep exact examples in the scoring pool so they still filter out weak matches.
            if whole in map(gamedev._joined, phrases):
                described.append(row)
            # The shape gamedev.search ranks. These records never join the reviewed ones.
            others.append({
                "id": row["term"], "term": row["term"], "aliases": aliases,
                "phrases": phrases, "definition": row["topic"] + " " + row.get("definition", ""),
                "implementation": row.get("implementation", ""), "tradeoff": row.get("check", ""),
                "examples": [], "row": row,
            })
    results = exact + aliased + qualified + described
    if len(results) < limit:
        results.extend(record["row"] for _, record in gamedev.search(query, others, {}, limit)
                       if record["row"] not in described)
    hits = results[:limit]
    types = {"glossary" if "definition" in row else "baseline" for row in (hits or rows)}
    status = types.pop() if len(types) == 1 else "mixed"
    return {"query": query, "status": status, "results": hits}


def command_check(args, rows, terms):
    files = {row["source"] for row in rows}
    topics = {(row["source"], row["topic"]) for row in rows}
    count = sum("definition" in r for r in rows)
    label = "vocabulary" if count else "baseline"
    print(f"OK: {len(rows)} {label} terms, {len(topics)} topics, {len(files)} file{'s' if len(files) != 1 else ''}.")
    print(f"{count} complete glossary entries, {len(rows) - count} open candidates.")
    visible = {row["term"] for row in unreviewed(rows, terms)}
    print(f"{len(rows) - len(visible)} hidden by a matching reviewed name, ID or alias.")
    for row in rows:
        if row["term"] not in visible:
            print(f"  {row['source']} - {row['term']}")


def command_search(args, rows, terms):
    result = search_result(args.query, rows, terms, args.limit)
    if args.json:
        gamedev._print_json(result)
        return
    reviewed = gamedev._term_named(args.query, terms)
    if reviewed:
        print(f"Reviewed entry available. Try python gamedev.py graph {reviewed['id']}")
    if not result["results"]:
        print("No glossary terms match. Try fewer or different words." if result["status"] == "glossary"
              else "No baseline terms match. Try fewer or different words.")
        return
    print({"glossary": "Reviewed glossary", "baseline": "Baseline terms, not reviewed:",
           "mixed": "Glossary and open candidates"}[result["status"]])
    for row in result["results"]:
        print(f"\n{row['term']}  ({row['topic']}, {row['source']})")
        if result["status"] == "mixed":
            print("Reviewed glossary" if "definition" in row else "Candidate, not reviewed")
        gamedev._print_wrapped(row["request"])
        if "definition" in row:
            for field in ("definition", "implementation", "check", "related"):
                gamedev._print_field(field.title(), row[field])
        if note := row.get("note"):
            gamedev._print_wrapped(note["definition"])
            if note["aliases"]:
                gamedev._print_field("Also called", ", ".join(note["aliases"]))
            gamedev._print_field("Try", note["try"])
            gamedev._print_field("Check", note["check"])
            if note["compare"]:
                gamedev._print_field("Compare", ", ".join(note["compare"]))
            gamedev._print_field("Reference", note["url"])


def main(argv=None, folder=VOCABULARY_DIR, data_dir=gamedev.DATA_DIR):
    parser = argparse.ArgumentParser(
        prog="vocabulary.py", description="Look up game development vocabulary offline."
    )
    commands = parser.add_subparsers(dest="command", required=True)
    check = commands.add_parser("check", help="validate and count the baseline terms")
    check.set_defaults(run=command_check)
    find = commands.add_parser("search", help="find baseline terms by shared words")
    find.add_argument("query", type=semantic._query, help="a term, topic or description")
    find.add_argument("--limit", type=semantic._limit, default=5, help="default: 5")
    find.add_argument("--json", action="store_true", help="print JSON")
    find.set_defaults(run=command_search)
    args = parser.parse_args(argv)
    try:
        rows = load(folder)
        terms, _ = gamedev.load(Path(data_dir))
    except gamedev.DataError as error:
        shown = error.problems if args.command == "check" else error.problems[:5]
        for problem in shown:
            print(f"error: {problem}", file=sys.stderr)
        if args.command != "check":
            print("Fix the files, then run: python vocabulary.py check", file=sys.stderr)
        return 1
    args.run(args, rows, terms)
    return 0


if __name__ == "__main__":
    # Piped output on Windows otherwise uses a legacy code page and can crash.
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8")
    sys.exit(main())
