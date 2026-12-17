#!/usr/bin/env python3
"""Look up baseline terms: a wide, unreviewed word list kept apart from the catalog.

    python vocabulary.py check
    python vocabulary.py search "keep both feet on the stairs" --limit 3 --json

Reads vocabulary/*.md except README.md, and the reviewed names in data/ so that a term added
to the catalog is no longer offered here. Works offline and writes nothing.

Exit codes: 0 success, 1 missing or malformed files, 2 bad usage.
"""

import argparse
import re
import sys
from pathlib import Path

import gamedev
import semantic

VOCABULARY_DIR = Path(__file__).resolve().parent / "vocabulary"
HEADER = "| Term | What someone might ask for |"
WARNING = "Baseline suggestions only. Check the fit before building."
DIVIDER = "| --- | --- |"
# "A*" is a real name, so a single asterisk is allowed.
MARKUP = re.compile(r"`|\*\*|\]\(|</?[A-Za-z][^>]*>")


def _read_row(line, where, problems):
    """Return (term, request), or None plus a problem."""
    cells = [cell.strip() for cell in line.split("|")]
    if len(cells) != 4 or cells[0] or cells[3]:
        problems.append(f"{where}: a row must look like '| term | request |'")
    elif not cells[1] or not cells[2]:
        problems.append(f"{where}: the term and the request cannot be blank")
    elif not gamedev._joined(cells[1]):
        problems.append(f"{where}: the term must include a letter or digit")
    elif MARKUP.search(line):
        problems.append(f"{where}: use plain text without markup")
    else:
        return cells[1], cells[2]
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
            if len(filled) == 1 and intro != WARNING:
                problems.append(f"{where}: the baseline warning is missing. Expected: {WARNING}")
        elif topic is None:
            intro = line
            if line.startswith(("|", "#")):
                problems.append(f"{where}: expected a '## Topic' heading first")
        elif table is None:
            if line == HEADER:
                table = "divider"
            else:
                problems.append(f"{where}: expected the table header '{HEADER}'")
                table = "rows"
        elif table == "divider":
            if line != DIVIDER:
                problems.append(f"{where}: expected '{DIVIDER}' below the table header")
            table = "rows"
        else:
            filled[opened] = True
            if row := _read_row(line, where, problems):
                yield where, {"term": row[0], "topic": topic, "request": row[1], "source": source}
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
        for where, row in _read_file(path, f"{folder.name}/{path.name}", problems):
            owner = owners.setdefault(gamedev._joined(row["term"]), where)
            if owner != where:
                problems.append(f"{where}: duplicate term {row['term']!r}, also at {owner}")
            rows.append(row)
    if problems:
        raise gamedev.DataError(problems)
    return rows


def unreviewed(rows, terms):
    """Drop rows whose name is already a name, id or alias in the reviewed catalog."""
    names = {gamedev._joined(name) for term in terms for name in gamedev._names(term)}
    return [row for row in rows if gamedev._joined(row["term"]) not in names]


def search_result(query, rows, terms, limit=5):
    """The JSON answer shared by this command and the MCP tool."""
    whole = gamedev._joined(query)
    exact, qualified, others = [], [], []
    for row in unreviewed(rows, terms):
        if gamedev._joined(row["term"]) == whole:
            exact.append(row)
        elif row["term"].endswith(")") and gamedev._joined(row["term"].partition(" (")[0]) == whole:
            qualified.append(row)
        else:
            # The shape gamedev.search ranks. These records never join the reviewed ones.
            others.append({
                "id": row["term"], "term": row["term"], "aliases": [],
                "phrases": [row["request"]], "definition": row["topic"],
                "implementation": "", "tradeoff": "", "examples": [], "row": row,
            })
    ranked = [record["row"] for _, record in gamedev.search(query, others, {}, limit)]
    return {"query": query, "status": "baseline", "results": (exact + qualified + ranked)[:limit]}


def command_check(args, rows, terms):
    files = {row["source"] for row in rows}
    topics = {(row["source"], row["topic"]) for row in rows}
    print(f"OK: {len(rows)} baseline terms, {len(topics)} topics, {len(files)} file{'s' if len(files) != 1 else ''}.")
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
        print("No baseline terms match. Try fewer or different words.")
        return
    print("Baseline terms, not reviewed:")
    for row in result["results"]:
        print(f"\n{row['term']}  ({row['topic']}, {row['source']})")
        gamedev._print_wrapped(row["request"])


def main(argv=None, folder=VOCABULARY_DIR, data_dir=gamedev.DATA_DIR):
    parser = argparse.ArgumentParser(
        prog="vocabulary.py", description="Look up unreviewed baseline terms, offline."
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
