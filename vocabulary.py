#!/usr/bin/env python3
"""Look up editorial glossary entries and any remaining candidate names.

    python vocabulary.py check
    python vocabulary.py search "keep both feet on the stairs" --limit 3 --json

Reads vocabulary/*.md except README.md, optional notes.json and evidence/*.json, and the reviewed
names in data/ so that a term added to the catalog is no longer offered here. Works offline.

Exit codes: 0 success, 1 missing or malformed files, 2 bad usage.
"""

import argparse
from collections import defaultdict
from functools import cached_property, lru_cache
import math
import os
import re
import stat
import sys
from pathlib import Path
from urllib.parse import urlsplit

import gamedev
import semantic

VOCABULARY_DIR = Path(__file__).resolve().parent / "vocabulary"
HEADER = "| Term | What someone might ask for |"
WARNING = "Baseline suggestions only. Check the fit before building."
DIVIDER = "| --- | --- |"
GLOSSARY = "Reviewed glossary. Implementation ideas and checks are suggestions for your project."
FULL_HEADER = HEADER + " Meaning | One way to build it | How to check | Compare |"
FULL_DIVIDER = DIVIDER + " --- | --- | --- | --- |"
MARKUP = gamedev.MARKUP
NOTE_TEXT = ("definition", "try", "check", "url")
NOTE_LISTS = {"aliases": 0, "phrases": 1, "compare": 0}
EVIDENCE_FIELDS = {"term", "game", *gamedev.OBSERVATION_TEXT}
EVIDENCE_KINDS = gamedev.EVIDENCE_KINDS
_source_url = gamedev._source_url
_printable = gamedev._printable


def source_key(address):
    """Anchors locate passages within a document. Retain query strings identifying revisions."""
    url = urlsplit(address)
    return url._replace(netloc=url.netloc.lower(), path=url.path or "/", fragment="").geturl()


def _claim(term, item, source_key=source_key, game_key=gamedev._joined):
    # A second source can support the same observation. Relabeling or re-dating
    # an existing citation does not turn it into another example.
    source = source_key(item["url"])
    return term, game_key(item["game"]), source, gamedev._fold(item["observation"])


def _attach_examples(rows, located, problems):
    glossary = {r["term"]: r for r in rows if "definition" in r}
    # Keep title and URL normalization local to a single validation pass.
    source = lru_cache(maxsize=65536)(source_key)
    game = lru_cache(maxsize=65536)(gamedev._joined)
    seen = {_claim(term, e, source, game) for term, row in glossary.items() for e in row.get("examples", [])}
    pending = []
    valid_urls = set()
    for where, item in located:
        if not isinstance(item, dict) or item.keys() != EVIDENCE_FIELDS:
            problems.append(f"{where}: expected an object with exactly {', '.join(sorted(EVIDENCE_FIELDS))}")
            continue
        if not gamedev._check_evidence(item, where, problems, valid_urls):
            continue
        term = item["term"]
        if term not in glossary:
            problems.append(f"{where}: unknown glossary term {term!r}")
        claim = _claim(term, item, source, game)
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


class _GlossaryRows(list):
    """Carry optional ranking data without adding it to API results or the web catalog."""

    def __init__(self, rows, cues):
        super().__init__(rows)
        self.cues = cues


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
    cues = _search_cues(folder)
    unknown = set(cues) - complete
    if unknown:
        raise gamedev.DataError([f"{folder}/cues.json: unknown glossary term {min(unknown)!r}"])
    return _GlossaryRows(rows, cues)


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


def _evidence_words(row):
    """Index a bounded sample without promoting game or edition names."""
    words = set()
    for item in row.get("examples", ())[:4]:
        body = item["observation"].removeprefix("The listing for " + item["game"] + " describes ")
        if not body.startswith(("The Steam listing for ", "The listing for ")):
            words.update(set(_tokens(body)) - set(_tokens(item["game"])))
    return frozenset(words)


@lru_cache(maxsize=32768)
def _root(word):
    """Extend the shared inflection rules to common plural and derived forms."""
    if word.endswith(("ches", "shes", "sses", "xes", "zes")):
        word = word[:-2]
    elif word.endswith(("ied", "ies")) and len(word) > 4:
        word = word[:-3] + "y"
    elif word.endswith("s") and not word.endswith(("ss", "us", "is")) and len(word) > 3:
        word = word[:-1]
    for suffix, replacement in (("ization", "ize"), ("ation", "ate"), ("tion", "t"),
                                ("sion", "s"), ("ment", ""), ("ness", ""), ("ly", "")):
        if word.endswith(suffix) and len(word) >= len(suffix) + 4:
            word = word[:-len(suffix)] + replacement
            break
    return gamedev._stem(word)


def _tokens(text):
    return [_root(w) for w in gamedev._words(text) if w not in gamedev.STOPWORDS]


def _search_cues(folder):
    """Unordered vocabulary written from concept names, topics and meanings alone."""
    problems = []
    path = folder / "cues.json"
    cues = {}
    if _local_file(path, problems, optional=True):
        cues = gamedev._read_json(path, str(path), dict, problems)
        for name, words in cues.items():
            if (not isinstance(words, str) or not re.fullmatch(r"[a-z0-9]+(?: [a-z0-9]+){8,17}", words)
                    or len(set(words.split())) != len(words.split())):
                problems.append(f"{path}: {name!r}: expected 9 to 18 distinct words")
    if problems:
        raise gamedev.DataError(problems)
    return cues


class GlossaryRanking(gamedev.LookupIndex):
    """Score descriptive fields and any phrases supplied by the caller."""

    def __init__(self, terms, games, *, cues=None):
        super().__init__(terms, games)
        self.cues = cues or {}

    @cached_property
    def _postings(self):
        # BM25F-style saturation across fields. Count a word only once per
        # field, keeping its positions for a small within-field proximity bonus.
        postings = defaultdict(dict)
        for pos, record in enumerate(self.terms):
            fields = (
                (" ".join(dict.fromkeys(gamedev._names(record))), 1.6),
                (record.get("topic", ""), .7),
                (record["definition"], 1.4),
                (record["implementation"], .8),
                (record["tradeoff"], .8),
                (" ".join(record["phrases"]), .8),
            )
            for field, (text, weight) in enumerate(fields):
                locations = defaultdict(list)
                for index, word in enumerate(_tokens(text)):
                    locations[word].append((field, index))
                for word, offsets in locations.items():
                    previous, positions = postings[word].get(pos, (0, ()))
                    postings[word][pos] = previous + weight, positions + tuple(offsets)
            # Unordered associations have no phrase or proximity signal.
            for word in set(_tokens(self.cues.get(record["term"], ""))):
                previous, positions = postings[word].get(pos, (0, ()))
                postings[word][pos] = previous + 1.2, positions
            for word in record.get("evidence_words", ()):
                previous, positions = postings[word].get(pos, (0, ()))
                postings[word][pos] = previous + 2.0, positions
        return postings

    def search(self, query, limit=5, *, exclude=()):
        whole = gamedev._joined(query)
        if whole in self._titles:
            return super().search(query, limit, exclude=exclude)

        runs = gamedev._runs(query) | {whole}
        named = {pos for run in runs for pos, _ in self._names.get(run, ())}
        exact = {pos for pos, _ in self._names.get(whole, ())}
        words = dict.fromkeys(_tokens(query))
        matches = {word: self._postings.get(word, {}) for word in words}
        # A complete game mention can scope a longer query. Never index
        # individual title words as part of every linked term.
        title_runs = runs & self._titles.keys()
        if title_runs:
            raw = gamedev._words(query)
            title_tokens = defaultdict(set)
            for run, start, end in gamedev._word_spans(query):
                if run in title_runs:
                    title_tokens[run].update(_tokens(" ".join(raw[start:end])))
        for run in title_runs:
            for _, key, _ in self._titles[run]:
                for word in title_tokens[run]:
                    entries = matches[word] = matches[word].copy()
                    for pos in self._linked.get(key, ()):
                        # A synthetic location distinguishes title matches
                        # from words found solely in observations.
                        entries[pos] = max(entries.get(pos, (0, ())), (3.0, ((-1, 0),)))

        content = set(words) - gamedev.WEAK_STEMS
        candidates = named.copy()
        weights = {}
        for word, entries in matches.items():
            if word in content:
                candidates.update(entries)
            weights[word] = (math.log1p((len(self.terms) + .5) / (len(entries) + .5))
                             if entries else gamedev.UNKNOWN_WORD_WEIGHT)
        candidates.difference_update(exclude)
        total = sum(weights[w] for w in words if w in content)
        ranked = []
        for pos in candidates:
            score = evidence = 0.0
            clues = 0
            previous = ()
            for word, entries in matches.items():
                if pos not in entries:
                    continue
                frequency, positions = entries[pos]
                value = weights[word] * 10 * frequency / (frequency + 1.25)
                if word not in content:
                    score += .2 * value
                    continue
                # Require corroboration for observations and loose associations.
                clues += 2 if positions else 1
                evidence += weights[word] * (1 if positions else .5)
                score += value
                if previous:
                    gap = min((abs(i - j) for f, i in previous for g, j in positions if f == g),
                              default=0)
                    if gap:
                        score += .35 * value / gap
                previous = positions

            if pos in exact:
                score += 100
            elif pos in named:
                score += 8
            elif clues < 2 or evidence < .2 * total:
                continue
            ranked.append((round(score, 2), self.terms[pos]))

        ranked.sort(key=lambda item: (-item[0], item[1]["id"]))
        return [item for item in ranked[:limit] if item[0] >= ranked[0][0] * .3]


class GlossaryIndex:
    """One validated catalog snapshot, shared by batch searches and agent tools."""

    def __init__(self, rows, terms):
        self.rows = rows
        self.visible = visible(rows, terms)
        self.keys = [defaultdict(list) for _ in range(4)]
        self.positions = {}
        self.records = []
        self.titles = defaultdict(set)
        self.by_game = defaultdict(list)
        game_key = lru_cache(maxsize=65536)(gamedev._joined)
        for row in self.visible:
            name = row["term"]
            note = row.get("note", {})
            aliases = note.get("aliases", [])
            phrases = [row["request"], *note.get("phrases", [])]
            for group, values in zip(self.keys, ([name], aliases,
                    [name.partition(" (")[0]] if name.endswith(")") else [], phrases)):
                for key in set(map(gamedev._joined, values)):
                    group[key].append(row)
            games = list(dict.fromkeys(e["game"] for e in row.get("examples", ())))
            for game in games:
                key = game_key(game)
                self.titles[key].add(game)
                self.by_game[key].append(row)
            self.positions[name] = len(self.records)
            self.records.append({
                "id": name, "term": name, "aliases": aliases, "phrases": phrases,
                "topic": row["topic"],
                # Open candidates have only their request as a description.
                "definition": row["definition"] if "definition" in row else " ".join(phrases),
                "implementation": row.get("implementation", ""), "tradeoff": row.get("check", ""),
                "examples": games, "row": row, "evidence_words": _evidence_words(row),
            })

    @cached_property
    def ranking(self):
        games = {title: {"title": title} for titles in self.titles.values() for title in titles}
        return GlossaryRanking(self.records, games, cues=getattr(self.rows, "cues", None))

    def title(self, query, canonical=None):
        words = gamedev._stems(query)
        whole = gamedev._joined(query)
        matches = [title for key in gamedev._runs(query) | {whole}
                   for title in self.titles.get(key, ())
                   if key == whole or (words and words <= gamedev._stems(title))]
        if canonical and gamedev._joined(canonical) == whole:
            return canonical
        if (canonical and gamedev._joined(canonical) in gamedev._runs(query)
                and words and words <= gamedev._stems(canonical)):
            matches.append(canonical)
        return max(matches, key=lambda t: (len(gamedev._joined(t)), t == canonical, t),
                   default=canonical)

    def search(self, query, limit=5, *, example_offset=0):
        whole = gamedev._joined(query)
        results = {row["term"]: row for group in self.keys for row in group.get(whole, ())}
        if len(results) < limit:
            # Direct names were already selected. Their score must not suppress
            # related, weaker hits. Keep exact player phrases in the ranking.
            excluded = {self.positions[r["term"]] for group in self.keys[:3]
                        for r in group.get(whole, ())}
            ranked = self.ranking.search(query, limit, exclude=excluded)
            for _, record in ranked:
                results.setdefault(record["term"], record["row"])
        hits = [example_page(row, query, example_offset) for row in list(results.values())[:limit]]
        types = {"glossary" if "definition" in r else "baseline" for r in (hits or self.rows)}
        status = types.pop() if len(types) == 1 else "mixed"
        return {"query": query, "status": status, "results": hits}


def semantic_catalog(rows, terms):
    """Include mechanics with no glossary equivalent. Never use player requests here."""
    fields = ("term", "topic", "definition", "implementation", "check")
    complete = [{k: row[k] for k in fields} for row in rows if row.get("definition")]
    known = {gamedev._joined(row["term"]) for row in complete}
    for term in terms:
        name = gamedev._joined(term["term"])
        if name not in known:
            known.add(name)
            checks = term.get("plan", {}).get("tests", [])
            complete.append(dict(term=term["term"], id=term["id"], topic="Gameplay mechanics",
                                 source="mechanics", definition=term["definition"],
                                 implementation=term["implementation"],
                                 check=" ".join(checks) or term["tradeoff"]))
    return complete


def codex_search(query, rows, terms, executable, limit=5, example_offset=0):
    """Let Codex choose from descriptions, then attach local evidence to its selections."""
    import codex_lookup
    records = semantic_catalog(rows, terms)
    answer = codex_lookup.lookup(query, records, executable=executable, limit=limit)
    by_term = {r["term"]: r for r in records}
    by_term.update({r["term"]: r for r in rows if r.get("definition")})
    hits = [example_page(by_term[item["term"]], query, example_offset)
            for item in answer["results"]]
    return {"query": query, "status": "glossary", "method": "codex",
            "selection": answer["status"], "results": hits,
            **({"clarification": answer["clarification"]} if "clarification" in answer else {})}


def search_result(query, rows, terms, limit=5, *, example_offset=0):
    """The JSON answer shared by this command and the MCP tool."""
    return GlossaryIndex(rows, terms).search(query, limit, example_offset=example_offset)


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
    executable = None if args.offline else args.codex_executable
    if executable:
        result = codex_search(args.query, rows, terms, executable, args.limit, args.example_offset)
    else:
        result = search_result(args.query, rows, terms, args.limit, example_offset=args.example_offset)
    if args.json:
        gamedev._print_json(result)
        return
    if result.get("clarification"):
        print(result["clarification"])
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
        if "request" in row:
            gamedev._print_wrapped(row["request"])
        if "definition" in row:
            for field in ("definition", "implementation", "check", "related"):
                if field in row:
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
    import codex_lookup
    parser = argparse.ArgumentParser(
        prog="vocabulary.py", description="Search locally or opt into ChatGPT Codex lookup."
    )
    commands = parser.add_subparsers(dest="command", required=True)
    check = commands.add_parser("check", help="validate and count the baseline terms")
    check.set_defaults(run=command_check)
    find = commands.add_parser("search", help="find glossary terms by shared words or game title")
    find.add_argument("query", type=semantic._query, help="a term, topic, description or game title")
    find.add_argument("--limit", type=semantic._limit, default=5, help="default: 5")
    find.add_argument("--example-offset", type=int, default=0, help="skip this many game examples per term")
    find.add_argument("--json", action="store_true", help="print JSON")
    mode = find.add_mutually_exclusive_group()
    mode.add_argument("--codex-executable", type=Path, default=os.environ.get("GAMEDEV_CODEX"),
                      help="send query and public concepts to ChatGPT via this trusted native Codex path")
    mode.add_argument("--offline", action="store_true", help="ignore GAMEDEV_CODEX, use local search only")
    find.set_defaults(run=command_search)
    args = parser.parse_args(argv)
    if getattr(args, "example_offset", 0) < 0:
        parser.error("example offset must be nonnegative")
    try:
        rows = load(folder)
        terms, _ = gamedev.load(Path(data_dir))
        args.run(args, rows, terms)
    except codex_lookup.LookupError as error:
        print(f"error: {error} Use --offline for local search.", file=sys.stderr)
        return 1
    except gamedev.DataError as error:
        shown = error.problems if args.command == "check" else error.problems[:5]
        for problem in shown:
            print(f"error: {problem}", file=sys.stderr)
        if args.command != "check":
            print("Fix the files, then run: python vocabulary.py check", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    # Piped output on Windows otherwise uses a legacy code page and can crash.
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8")
    sys.exit(main())
