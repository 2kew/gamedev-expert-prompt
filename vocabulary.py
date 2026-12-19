#!/usr/bin/env python3
"""Look up editorial glossary entries and any remaining candidate names.

    python vocabulary.py check
    python vocabulary.py search "keep both feet on the stairs" --limit 3 --json

Reads vocabulary/*.md except README.md, optional notes.json and evidence/*.json, and the reviewed
names in data/ so that a term added to the catalog is no longer offered here. Works offline.

Exit codes: 0 success, 1 missing or malformed files, 2 bad usage.
"""

import argparse
import re
import stat
import sys
from pathlib import Path
from urllib.parse import unquote, urlsplit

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
EVIDENCE_FIELDS = {"term", "game", "url", "locator", "kind", "observation", "reviewed"}
EVIDENCE_KINDS = ("behavior", "implementation", "production")
DNS_LABEL = re.compile(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?")
INVISIBLE = re.compile(r"[\u034f\u115f\u1160\u17b4\u17b5\u180b-\u180f\u2800\u3164\ufe00-\ufe0f\uffa0\U000e0100-\U000e01ef]")
SECRET_PARAM = re.compile(
    r"(?:^|[/?#&;])[^/?#&;=]*(?:token|password|passwd|passphrase|pwd|secret|signature|sig|"
    r"key(?:[-_]?id)?|credentials?|session(?:[-_]?id)?|auth(?:orization)?|jwt|bearer|code)\s*=", re.I
)


def _printable(value):
    # Some blank glyphs and default-ignorable code points pass str.isprintable().
    return value.isprintable() and not INVISIBLE.search(value)


def _source_url(url):
    """Accept documentation links, including revision queries and source anchors, offline."""
    if re.search(r'[\s<>"\\{}|^]|%(?![0-9a-fA-F]{2})', url):
        return False
    try:
        parts = urlsplit(url)
        decoded = unquote(url, errors="strict")
    except ValueError:
        return False
    host = parts.hostname
    # Only DNS names. Reject userinfo, ports, numeric IPs and local-only hostnames.
    if (parts.scheme != "https" or not host or host != parts.netloc.lower()
            or len(host) > 253 or "." not in host
            or not re.fullmatch("[a-z]{2,63}", host.rsplit(".", 1)[1])
            or host.endswith((".localhost", ".local", ".internal", ".lan", ".home", ".arpa"))
            or not all(DNS_LABEL.fullmatch(label) for label in host.split("."))):
        return False
    return (_printable(decoded) and "\\" not in decoded and not SECRET_PARAM.search(decoded)
            and not re.search(r"://[^/?#]*@", decoded))


def source_key(address):
    """Anchors locate passages within a document. Retain query strings identifying revisions."""
    url = urlsplit(address)
    return url._replace(netloc=url.netloc.lower(), path=url.path or "/", fragment="").geturl()


def _claim(term, item):
    # A second source can support the same observation. Relabeling or re-dating
    # an existing citation does not turn it into another example.
    source = source_key(item["url"])
    return term, gamedev._joined(item["game"]), source, gamedev._fold(item["observation"])


def _attach_examples(rows, located, problems):
    glossary = {r["term"]: r for r in rows if "definition" in r}
    seen = {_claim(term, e) for term, row in glossary.items() for e in row.get("examples", [])}
    pending = []
    valid_urls = set()
    for where, item in located:
        if not isinstance(item, dict) or item.keys() != EVIDENCE_FIELDS:
            problems.append(f"{where}: expected an object with exactly {', '.join(sorted(EVIDENCE_FIELDS))}")
            continue
        invalid = [k for k, v in item.items() if not gamedev._is_text(v) or v != v.strip()
                   or not _printable(v) or (k != "url" and (MARKUP.search(v) or not (re.search(r"[^\W_]", v) or gamedev._joined(v))))]
        if invalid:
            problems.append(f"{where}: expected plain, non-empty text without control or invisible "
                            f"characters in {', '.join(invalid)}")
            continue
        term = item["term"]
        if term not in glossary:
            problems.append(f"{where}: unknown glossary term {term!r}")
        if item["kind"] not in EVIDENCE_KINDS:
            problems.append(f"{where}: expected kind {' or '.join(EVIDENCE_KINDS)}")
        gamedev._check_date(item, where, problems)
        if item["url"] not in valid_urls and not _source_url(item["url"]):
            problems.append(f"{where}: expected a public HTTPS url without credentials or secrets")
            continue
        valid_urls.add(item["url"])
        claim = _claim(term, item)
        if claim in seen:
            problems.append(f"{where}: duplicate claim for {term!r} in {item['game']!r}")
        seen.add(claim)
        pending.append((term, {k: v for k, v in item.items() if k != "term"}))
    if not problems:
        for term, example in pending:
            glossary[term].setdefault("examples", []).append(example)


def attach_examples(rows, records):
    """Validate flat evidence against loaded glossary rows, then append in place as one batch."""
    if not isinstance(records, list):
        raise gamedev.DataError(["evidence: expected an array of records"])
    problems = []
    _attach_examples(rows, ((f"evidence #{i}", item) for i, item in enumerate(records, 1)), problems)
    if problems:
        raise gamedev.DataError(problems)


def evidence_paths(folder):
    """List only direct evidence files. Never descend into a link or junction."""
    directory = Path(folder) / "evidence"
    try:
        info = directory.lstat()
        if (not stat.S_ISDIR(info.st_mode)
                or getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT):
            raise gamedev.DataError([f"{directory}: expected a directory without links"])
        return sorted(p for p in directory.iterdir() if p.name.endswith(".json"))
    except FileNotFoundError:
        return []
    except OSError as error:
        raise gamedev.DataError([f"{directory}: cannot read: {error}"]) from error


def _evidence(folder, problems):
    for path in evidence_paths(folder):
        if _local_file(path, problems):
            source = f"{folder.name}/evidence/{path.name}"
            for i, item in enumerate(gamedev._read_json(path, source, list, problems), 1):
                yield f"{source} #{i}", item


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
    try:
        info = folder.lstat()
    except OSError as error:
        raise gamedev.DataError([f"{folder}: cannot read vocabulary directory"]) from error
    if not stat.S_ISDIR(info.st_mode) or getattr(info, "st_reparse_tag", 0):
        raise gamedev.DataError([f"{folder}: expected a directory without links"])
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
    _attach_examples(rows, _evidence(folder, problems), problems)
    complete = {row["term"] for row in rows if "definition" in row}
    for row in rows:
        if "related" in row and (row["related"] == row["term"] or row["related"] not in complete):
            problems.append(f"{row['source']}: {row['term']}: compare a different glossary entry")
    if problems:
        raise gamedev.DataError(problems)
    return rows


def visible(rows, terms, *, retain_evidence=True):
    """Retain independent observations when a concept also has a mechanics entry."""
    names = {gamedev._joined(name) for term in terms for name in gamedev._names(term)}
    return [row for row in rows if (retain_evidence and row.get("examples"))
            or gamedev._joined(row["term"]) not in names]


# Kept for clients using the original function to filter duplicate names.
unreviewed = visible


def example_page(row, query, offset=0, limit=6):
    """Bound common terms without burying the exact game the user requested."""
    examples = row.get("examples", [])
    if len(examples) <= limit and not offset:
        return row
    target = gamedev._joined(query)
    ordered = sorted(examples, key=lambda e: gamedev._joined(e["game"]) != target)
    return {**row, "examples": ordered[offset:offset+limit], "example_count": len(ordered),
            "example_offset": offset, "next_offset": offset+limit if offset+limit < len(ordered) else None}


def search_result(query, rows, terms, limit=5, *, example_offset=0):
    """The JSON answer shared by this command and the MCP tool."""
    whole = gamedev._joined(query)
    exact, aliased, qualified, described, others = [], [], [], [], []
    games = {}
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
            titles = list(dict.fromkeys(e["game"] for e in row.get("examples", [])))
            for title in titles:
                games[title] = {"title": title}
            # The shape gamedev.search ranks. These records never join the reviewed ones.
            others.append({
                "id": row["term"], "term": row["term"], "aliases": aliases,
                "phrases": phrases, "definition": row["topic"] + " " + row.get("definition", ""),
                "implementation": row.get("implementation", ""), "tradeoff": row.get("check", ""),
                "examples": titles, "row": row,
            })
    results = exact + aliased + qualified + described
    if len(results) < limit:
        results.extend(record["row"] for _, record in gamedev.search(query, others, games, limit)
                       if record["row"] not in described)
    hits = [example_page(row, query, example_offset) for row in results[:limit]]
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
    covered = [r for r in rows if r.get("examples")]
    if covered:
        print(f"{sum(len(r['examples']) for r in covered)} game observations across "
              f"{len(covered)} glossary entries.")
    visible = {row["term"] for row in unreviewed(rows, terms)}
    print(f"{len(rows) - len(visible)} hidden by a matching reviewed name, ID or alias.")
    for row in rows:
        if row["term"] not in visible:
            print(f"  {row['source']} - {row['term']}")


def command_search(args, rows, terms):
    result = search_result(args.query, rows, terms, args.limit, example_offset=args.example_offset)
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
        for e in row.get("examples", []):
            gamedev._print_field(f"{e['game']} ({e['kind']})", e["observation"])
            gamedev._print_field("Locator", e["locator"])
            print(f"  Source (reviewed {e['reviewed']}): {e['url']}")

        if row.get("next_offset") is not None:
            print(f"  More examples available. Repeat this query with --example-offset {row['next_offset']}.")


def main(argv=None, folder=VOCABULARY_DIR, data_dir=gamedev.DATA_DIR):
    parser = argparse.ArgumentParser(
        prog="vocabulary.py", description="Look up game development vocabulary offline."
    )
    commands = parser.add_subparsers(dest="command", required=True)
    check = commands.add_parser("check", help="validate and count the baseline terms")
    check.set_defaults(run=command_check)
    find = commands.add_parser("search", help="find glossary terms by shared words or game title")
    find.add_argument("query", type=semantic._query, help="a term, topic, description or game title")
    find.add_argument("--limit", type=semantic._limit, default=5, help="default: 5")
    find.add_argument("--example-offset", type=int, default=0, help="skip this many game examples per term")
    find.add_argument("--json", action="store_true", help="print JSON")
    find.set_defaults(run=command_search)
    args = parser.parse_args(argv)
    if getattr(args, "example_offset", 0) < 0:
        parser.error("example offset must be nonnegative")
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
