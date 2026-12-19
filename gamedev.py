#!/usr/bin/env python3
"""Look up and maintain the local game development vocabulary in data/.

Standard library only, offline, and no cache: every run reads the files on disk.

    python gamedev.py search "jump just after walking off a ledge"
    python gamedev.py plan "slow down when I land after jumping"
    python gamedev.py graph "coyote time" --depth 2 --engine godot
    python gamedev.py graph "coyote time" --to "state machine"
    python gamedev.py check
    python gamedev.py stale --days 180

Exit codes: 0 success (including no match), 1 data problem, 2 bad usage.
"""

import argparse
import json
import math
import re
import sys
import textwrap
import unicodedata
from collections import Counter, defaultdict, deque
from datetime import date, timedelta
from functools import cached_property
from graphlib import CycleError, TopologicalSorter
from pathlib import Path
from urllib.parse import unquote, urlsplit

DATA_DIR = Path(__file__).resolve().parent / "data"

TERM_TEXT = ("id", "term", "definition", "implementation", "tradeoff", "reviewed")
TERM_LISTS = ("aliases", "phrases", "related", "examples")
PLAN_LISTS = {"options": 2, "steps": 1, "interrupts": 1, "tests": 2}  # Minimum entries.
PLAN_MIN_CASES = 2
GAME_TEXT = ("title", "observation", "url", "reviewed")
OBSERVATION_TEXT = ("observation", "url", "locator", "kind", "reviewed")
EVIDENCE_KINDS = ("behavior", "implementation", "production")
DNS_LABEL = re.compile(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?")
INVISIBLE = re.compile(r"[\u034f\u115f\u1160\u17b4\u17b5\u180b-\u180f\u2800\u3164\ufe00-\ufe0f\uffa0\U000e0100-\U000e01ef]")
SECRET_PARAM = re.compile(
    r"(?:^|[/?#&;])[^/?#&;=]*(?:token|password|passwd|passphrase|pwd|secret|signature|sig|"
    r"key(?:[-_]?id)?|credentials?|session(?:[-_]?id)?|auth(?:orization)?|jwt|bearer|code)\s*=", re.I
)
# "A*" is a real name, so a single asterisk is allowed.
MARKUP = re.compile(r"`|\*\*|\]\(|</?[A-Za-z][^>]*>")
ENGINES = {"unity": "Unity", "unreal": "Unreal", "godot": "Godot",
           "threejs": "Three.js", "bevy": "Bevy", "custom": "Custom"}
# type: (heading for a term's own links, verb for a single link). Only "requires" is a
# prerequisite. The order here is the order links are shown and followed.
LINK_TYPES = {
    "requires": ("Needs first (prerequisites)", "requires"),
    "exception": ("Exceptions to handle", "has an exception in"),
    "alternative": ("Or choose instead (optional)", "could be swapped for"),
    "interacts": ("Also affects (optional)", "interacts with"),
}
KEBAB = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")
ISO_DATE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")


class DataError(Exception):
    """Local data is missing or invalid. Carries every problem found."""

    def __init__(self, problems):
        super().__init__("\n".join(problems))
        self.problems = problems


# --- Loading and validation -------------------------------------------------


def _unique_keys(pairs):
    # json.loads silently keeps the last duplicate key, which would hide a lost game.
    result = dict(pairs)
    if len(result) != len(pairs):
        seen = set()
        for key, _ in pairs:
            if key in seen:
                raise ValueError(f"duplicate key {key!r}")
            seen.add(key)
    return result


def _read_json(path, label, expected, problems):
    """Return parsed JSON of the expected type, or an empty one plus a problem."""
    try:
        text = path.read_text(encoding="utf-8-sig")
        value = json.loads(text, object_pairs_hook=_unique_keys)
    except FileNotFoundError:
        problems.append(f"{label}: file not found at {path}")
    except json.JSONDecodeError as error:
        problems.append(
            f"{label}: invalid JSON at line {error.lineno}, "
            f"column {error.colno}: {error.msg}"
        )
    except (OSError, ValueError) as error:
        problems.append(f"{label}: cannot read: {error}")
    else:
        if isinstance(value, expected):
            return value
        kind = "array" if expected is list else "object"
        problems.append(f"{label}: top level must be a JSON {kind}")
    return expected()


def _is_text(value):
    return isinstance(value, str) and bool(value.strip())


def _fold(text):
    return " ".join(text.casefold().split())


def _repeated(values):
    return [value for value, n in Counter(map(_fold, values)).items() if n > 1]


def _check_text(record, fields, where, problems):
    for field in fields:
        if field not in record:
            problems.append(f"{where}: missing '{field}'")
        elif not _is_text(record[field]):
            problems.append(f"{where}: '{field}' must be a non-empty string")


def _check_list(record, field, minimum, where, problems):
    values = record.get(field)
    if field not in record:
        problems.append(f"{where}: missing '{field}'")
    elif not isinstance(values, list) or not all(map(_is_text, values)):
        problems.append(f"{where}: '{field}' must be an array of non-empty strings")
    elif len(values) < minimum:
        needed = "one entry" if minimum == 1 else f"{minimum} entries"
        problems.append(f"{where}: '{field}' needs at least {needed}")
    else:
        for value in _repeated(values):
            problems.append(f"{where}: '{field}' repeats {value!r}")


def _check_plan(plan, where, problems):
    """Check the optional plan that turns a term into questions, steps and tests."""
    if not isinstance(plan, dict):
        problems.append(f"{where}: must be a JSON object")
        return
    _check_text(plan, ("question",), where, problems)
    for field, minimum in PLAN_LISTS.items():
        _check_list(plan, field, minimum, where, problems)
    cases = plan.get("cases")
    if "cases" not in plan:
        problems.append(f"{where}: missing 'cases'")
    elif not isinstance(cases, list):
        problems.append(f"{where}: 'cases' must be an array of objects")
    else:
        if len(cases) < PLAN_MIN_CASES:
            problems.append(f"{where}: 'cases' needs at least {PLAN_MIN_CASES} entries")
        for number, case in enumerate(cases, 1):
            if isinstance(case, dict):
                _check_text(case, ("when", "then"), f"{where}: case {number}", problems)
            else:
                problems.append(f"{where}: case {number}: must be a JSON object")


def _check_date(record, where, problems):
    value = record.get("reviewed")
    if not _is_text(value):
        return  # Already reported by _check_text.
    try:
        if not ISO_DATE.fullmatch(value):
            raise ValueError
        reviewed = date.fromisoformat(value)
    except ValueError:
        problems.append(
            f"{where}: 'reviewed' must be a real date as YYYY-MM-DD, got {value!r}"
        )
        return
    # One day of slack for contributors in later time zones.
    if reviewed > date.today() + timedelta(days=1):
        problems.append(f"{where}: 'reviewed' is in the future: {value}")


def _is_https(url):
    try:
        parts = urlsplit(url)
        return parts.scheme == "https" and bool(parts.hostname) and not re.search(r"\s", url)
    except ValueError:
        return False


def _printable(value):
    # Some blank glyphs and default-ignorable code points pass str.isprintable().
    return value.isprintable() and (value.isascii() or not INVISIBLE.search(value))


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


def _check_evidence(item, where, problems, valid_urls=None):
    """Validate a scoped observation or glossary example after checking its fields."""
    before = len(problems)
    invalid = [k for k, v in item.items()
               if not _is_text(v) or v != v.strip() or not _printable(v)
               or (k != "url" and (MARKUP.search(v) or not (re.search(r"[^\W_]", v) or _joined(v))))]
    if invalid:
        problems.append(f"{where}: expected plain, non-empty text without control or invisible "
                        f"characters in {', '.join(invalid)}")
        return False
    if item["kind"] not in EVIDENCE_KINDS:
        problems.append(f"{where}: expected kind {' or '.join(EVIDENCE_KINDS)}")
    _check_date(item, where, problems)
    if valid_urls is None or item["url"] not in valid_urls:
        if not _source_url(item["url"]):
            problems.append(f"{where}: expected a public HTTPS url without credentials or secrets")
            return False
        if valid_urls is not None:
            valid_urls.add(item["url"])
    return len(problems) == before


def _check_observations(term, where, problems):
    observations = term["observations"]
    if not isinstance(observations, dict) or not observations:
        problems.append(f"{where}: 'observations' must be a non-empty JSON object")
        return
    for game_id, note in observations.items():
        label = f"{where}: observations[{game_id!r}]"
        if not isinstance(term.get("examples"), list) or game_id not in term["examples"]:
            problems.append(f"{label}: game must appear in 'examples'")
        if not isinstance(note, dict) or note.keys() != set(OBSERVATION_TEXT):
            problems.append(f"{label}: expected an object with exactly {', '.join(OBSERVATION_TEXT)}")
            continue
        _check_evidence(note, label, problems)


def _check_game(game_id, game, problems):
    """Check one game. Return whether it is valid."""
    where = f"games.json: {game_id}"
    before = len(problems)
    if not KEBAB.fullmatch(game_id):
        problems.append(f"{where}: game id must be kebab-case")
    if not isinstance(game, dict):
        problems.append(f"{where}: must be a JSON object")
        return False
    _check_text(game, GAME_TEXT, where, problems)
    if "locator" in game:
        _check_text(game, ("locator",), where, problems)
    if "kind" in game and game["kind"] not in EVIDENCE_KINDS:
        problems.append(f"{where}: 'kind' must be {' or '.join(EVIDENCE_KINDS)}")
    aliases = game.get("aliases", [])
    if not isinstance(aliases, list) or not all(map(_is_text, aliases)):
        problems.append(f"{where}: 'aliases' must be an array of non-empty strings")
    elif _repeated(aliases):
        problems.append(f"{where}: duplicate game alias")
    _check_date(game, where, problems)
    if _is_text(game.get("url")) and not _is_https(game["url"]):
        problems.append(f"{where}: 'url' must be a valid https:// address")
    return len(problems) == before


def _check_term(term, where, problems):
    """Check one record on its own. Return whether it is valid."""
    if not isinstance(term, dict):
        problems.append(f"{where}: must be a JSON object")
        return False
    before = len(problems)
    _check_text(term, TERM_TEXT, where, problems)
    _check_date(term, where, problems)
    if _is_text(term.get("id")) and not KEBAB.fullmatch(term["id"]):
        problems.append(f"{where}: 'id' must be kebab-case")
    for field in TERM_LISTS:
        _check_list(term, field, 1 if field == "phrases" else 0, where, problems)
    if "observations" in term:
        _check_observations(term, where, problems)
    if "plan" in term:
        _check_plan(term["plan"], f"{where}: plan", problems)
    return len(problems) == before


def _check_links(located, all_ids, games, problems):
    """Check duplicates and references between individually valid records."""
    id_owner, name_owner = {}, {}
    for where, term in located:
        term_id, name = term["id"], _joined(term["term"])
        if term_id in id_owner:
            problems.append(f"{where}: duplicate id, also in {id_owner[term_id]}")
        if not name:
            problems.append(f"{where}: term must include a letter or digit")
        elif name in name_owner:
            problems.append(
                f"{where}: duplicate term {term['term']!r}, also in {name_owner[name]}"
            )
        id_owner.setdefault(term_id, where)
        name_owner.setdefault(name, where)

    for where, term in located:
        owner = name_owner.setdefault(_joined(term["id"]), where)
        if owner != where:
            problems.append(f"{where}: id conflicts with a name or id in {owner}")

    for where, term in located:
        for alias in term["aliases"]:
            key = _joined(alias)
            if not key:
                problems.append(f"{where}: alias must include a letter or digit")
                continue
            owner = name_owner.setdefault(key, where)
            if _fold(alias) == _fold(term["term"]):
                problems.append(f"{where}: alias {alias!r} repeats its own term")
            elif owner != where:
                problems.append(f"{where}: alias {alias!r} is already the term, id or alias in {owner}")
        for related in term["related"]:
            if related == term["id"]:
                problems.append(f"{where}: 'related' points to itself")
            elif related not in all_ids:
                problems.append(f"{where}: related term {related!r} does not exist")
        for game_id in term["examples"]:
            if game_id not in games:
                problems.append(f"{where}: example game {game_id!r} is not in games.json")


def _game_names(key, game):
    return (game["title"], key, *game.get("aliases", []))


def load(data_dir):
    """Return (terms, games), or raise DataError listing every problem."""
    problems, located, all_ids = [], [], set()

    games = _read_json(data_dir / "games.json", "games.json", dict, problems)
    game_names = {}
    for key, game in games.items():
        if not _check_game(key, game, problems):
            continue
        for name in _game_names(key, game):
            normalized = _joined(name)
            if not normalized:
                problems.append(f"games.json: {key}: names need a letter or digit")
            elif game_names.setdefault(normalized, key) != key:
                problems.append(
                    f"games.json: {key}: duplicate title or alias {name!r}, "
                    f"also in {game_names[normalized]}"
                )

    paths = sorted((data_dir / "terms").glob("*.json"))
    if not paths:
        problems.append(f"terms: no .json files found in {data_dir / 'terms'}")
    for path in paths:
        label = f"terms/{path.name}"
        for number, term in enumerate(_read_json(path, label, list, problems), 1):
            term_id = term.get("id") if isinstance(term, dict) else None
            where = f"{label}: entry {number}"
            if _is_text(term_id):
                where += f" ({term_id})"
                all_ids.add(term_id)
            if _check_term(term, where, problems):
                located.append((where, term))
    _check_links(located, all_ids, games, problems)

    if not problems and not located:
        problems.append("terms: the term files contain no entries")
    if problems:
        raise DataError(problems)
    return [term for _, term in located], games


def _check_node(node, where, term_id, term_ids, techniques, problems):
    """Check one term's entry in the graph."""
    if not isinstance(node, dict):
        problems.append(f"{where}: must be a JSON object")
        return
    _check_text(node, ("intent",), where, problems)
    _check_list(node, "tests", 1, where, problems)
    before = len(problems)
    _check_list(node, "techniques", 0, where, problems)
    if len(problems) == before:
        for technique in node["techniques"]:
            if technique not in techniques:
                problems.append(f"{where}: technique {technique!r} does not exist")

    links = node.get("links")
    if "links" not in node:
        problems.append(f"{where}: missing 'links'")
        return
    if not isinstance(links, list):
        problems.append(f"{where}: 'links' must be an array of objects")
        return
    seen = set()
    for number, link in enumerate(links, 1):
        spot = f"{where}: link {number}"
        if not isinstance(link, dict):
            problems.append(f"{spot}: must be a JSON object")
            continue
        _check_text(link, ("type", "target", "why"), spot, problems)
        kind, target = link.get("type"), link.get("target")
        if _is_text(kind) and kind not in LINK_TYPES:
            problems.append(f"{spot}: 'type' must be one of {', '.join(LINK_TYPES)}, got {kind!r}")
        if not _is_text(target):
            continue
        if target == term_id:
            problems.append(f"{spot}: points to its own term")
        elif target not in term_ids:
            problems.append(f"{spot}: target term {target!r} does not exist")
        if _is_text(kind):
            if (kind, target) in seen:
                problems.append(f"{spot}: repeats the {kind!r} link to {target!r}")
            seen.add((kind, target))
    for target in sorted(target for kind, target in seen if kind == "requires"):
        if ("alternative", target) in seen:
            problems.append(f"{where}: {target!r} cannot be both 'requires' and 'alternative'")


def _check_prerequisites(nodes, problems):
    """Report a chain of 'requires' links that leads back to its start.

    Other link types may form cycles. Prerequisites may not, or nothing could be built first.
    """
    needs = {
        term_id: [link["target"] for link in node["links"] if link["type"] == "requires"]
        for term_id, node in nodes.items()
    }
    try:
        TopologicalSorter(needs).prepare()
    except CycleError as error:
        # graphlib lists each prerequisite before the term that needs it.
        chain = " -> ".join(reversed(error.args[1]))
        problems.append(f"graph.json: nodes: 'requires' links form a cycle: {chain}")


def _check_technique(technique_id, technique, where, problems):
    if not KEBAB.fullmatch(technique_id):
        problems.append(f"{where}: technique id must be kebab-case")
    if not isinstance(technique, dict):
        problems.append(f"{where}: must be a JSON object")
        return
    _check_text(technique, ("title",), where, problems)
    engines = technique.get("engines")
    if not isinstance(engines, dict):
        problem = "missing 'engines'" if "engines" not in technique else "'engines' must be a JSON object"
        problems.append(f"{where}: {problem}")
        return
    for engine in engines:
        if engine not in ENGINES:
            problems.append(f"{where}: unknown engine {engine!r}, expected {', '.join(ENGINES)}")
    for engine in ENGINES:
        spot = f"{where}: {engine}"
        if engine not in engines:
            problems.append(f"{where}: missing engine {engine!r}")
        elif not isinstance(engines[engine], dict):
            problems.append(f"{spot}: must be a JSON object")
        else:
            _check_text(engines[engine], ("advice", "url"), spot, problems)
            url = engines[engine].get("url")
            if _is_text(url) and not _is_https(url):
                problems.append(f"{spot}: 'url' must be a valid https:// address")


def load_graph(data_dir, terms):
    """Return the graph, None if this copy has no graph.json, or raise DataError.

    Takes terms that already passed load(), so an unknown id is a real mistake here.
    """
    path = data_dir / "graph.json"
    if not path.exists():
        return None
    problems = []
    graph = _read_json(path, "graph.json", dict, problems)
    if problems:
        raise DataError(problems)

    _check_text(graph, ("reviewed",), "graph.json", problems)
    _check_date(graph, "graph.json", problems)
    sections = {}
    for field in ("nodes", "techniques"):
        sections[field] = graph.get(field)
        if not isinstance(sections[field], dict):
            problem = f"missing '{field}'" if field not in graph else f"'{field}' must be a JSON object"
            problems.append(f"graph.json: {problem}")
    if not all(isinstance(section, dict) for section in sections.values()):
        raise DataError(problems)

    term_ids = {term["id"] for term in terms}
    for term_id, node in sections["nodes"].items():
        where = f"graph.json: nodes: {term_id}"
        if term_id not in term_ids:
            problems.append(f"{where}: term does not exist")
        _check_node(node, where, term_id, term_ids, sections["techniques"], problems)
    for technique_id, technique in sections["techniques"].items():
        where = f"graph.json: techniques: {technique_id}"
        _check_technique(technique_id, technique, where, problems)
    if not problems:  # Following links needs every node to be well formed.
        _check_prerequisites(sections["nodes"], problems)
    if problems:
        raise DataError(problems)
    return graph


# --- Search -----------------------------------------------------------------

# Words that say nothing about which mechanic is meant.
STOPWORDS = frozenset(
    """
    a about also am an and any are as at be been being but by call called can could
    did do does doing dont feature feel feels for from game games get gets give had
    has have having how i if im in into is isnt it its ive kind kinda know let like
    lot make makes making me mechanic my name need of on or our please really should
    show so some something sort stuff such technique term than that thats the their
    them then there these they thing things this those to too use used uses using
    very video want wants was way we were what whats when where which while who why
    will with word would you your
    arent cant couldnt didnt doesnt hadnt hasnt havent shouldnt wasnt werent wont wouldnt
    """.split()
)
# Words that help choose between good matches but are not evidence on their own.
WEAK_WORDS = frozenset(
    """
    after again all always back before bit down even every just last more most never new not
    no off once one only out over right still two up until without work
    """.split()
)

# field: (ranking weight, how strongly a match counts as evidence of relevance)
FIELDS = {
    "names": (10, 1.0),
    "game": (8, 1.0),
    "phrases": (6, 1.0),
    "definition": (3, 0.7),
    "details": (1, 0.4),
}
UNKNOWN_WORD_WEIGHT = 2.0  # Query words that appear nowhere in the vocabulary.
MIN_RELEVANCE = 0.3  # Share of the query a result must account for.
MIN_SHARE_OF_BEST = 0.5  # Results far below the best match are filler.
PLAN_SHARE_OF_BEST = 0.75  # A plan is a single answer, so it must rank near the top.
MIN_PLAN_SCORE = 60  # A weak overlap can win by default when nothing else fits.
MIN_GRAPH_SCORE = 60
AMBIGUOUS_SHARE = 0.75  # A runner-up this close to the best match is equally plausible.


def _stem(word):
    """Fold common endings so 'landing', 'lands' and 'landed' compare equal."""
    if word.endswith("ies") and len(word) > 4:
        return word[:-3] + "y"
    if word.endswith("s") and not word.endswith(("ss", "us", "is")) and len(word) > 3:
        word = word[:-1]
    for ending in ("ing", "ed"):
        root = word[: -len(ending)]
        if (
            word.endswith(ending)
            and not word.endswith("eed")
            and len(root) > 2
            and re.search("[aeiouy]", root)
        ):
            if root[-1] == root[-2] and root[-1] not in "lsz":
                root = root[:-1]
            word = root
            break
    return word[:-1] if word.endswith("e") and len(word) > 3 else word


_WORD = re.compile(r"[^\W_]+")


def _words(text):
    text = text.casefold()
    if not text.isascii():
        text = unicodedata.normalize("NFKD", text)
        text = "".join(char for char in text if not unicodedata.combining(char))
    return _WORD.findall(text.replace("'", "").replace("’", ""))


def _stems(text):
    return {_stem(word) for word in _words(text) if word not in STOPWORDS}


WEAK_STEMS = frozenset(map(_stem, WEAK_WORDS))


def _joined(text):
    """Spacing-insensitive form, so 'hit stop', 'hit-stop' and 'hitstop' agree."""
    # Stemming each piece first removes the middle 'e' in e.g. 'dodge roll'.
    return "".join(_words(text))


def _word_spans(text, longest=10):
    """Yield joined runs and their original word positions."""
    words = _words(text)
    for start in range(len(words)):
        for end in range(start + 1, min(start + longest, len(words)) + 1):
            yield "".join(words[start:end]), start, end


def _runs(text, longest=10):
    """Every run of consecutive query words, in _joined form."""
    return {name for name, _, _ in _word_spans(text, longest)}


def _names(term):
    return [term["term"], term["id"], *term["aliases"]]


class LookupIndex:
    """Reusable lookups for one catalog. Rebuild after changing terms or games.

    Keep the original records for results. Build the word index only when ranking
    is needed, so checking existing names and authored phrases stays inexpensive.
    """

    def __init__(self, terms, games):
        self.terms = terms
        self._titles = defaultdict(list)
        self._linked = defaultdict(list)
        for order, (key, game) in enumerate(games.items()):
            for name in dict.fromkeys(_game_names(key, game)):
                self._titles[_joined(name)].append((order, key, _stems(name)))
        for pos, term in enumerate(terms):
            for key in term["examples"]:
                self._linked[key].append(pos)

    @cached_property
    def _names(self):
        names = defaultdict(list)
        for pos, term in enumerate(self.terms):
            for name in _names(term):
                names[_joined(name)].append((pos, name))
        return names

    @cached_property
    def _mentions(self):
        return {name: self.terms[entries[-1][0]]["id"] for name, entries in self._names.items()}

    @cached_property
    def _owners(self):
        owners = defaultdict(list)
        for term in self.terms:
            for key in set(map(_phrase_key, term["phrases"])):
                if key:
                    owners[key].append(term)
        return owners

    @cached_property
    def _postings(self):
        """Map each word to the strongest matching field per term.

        Game words depend on which complete titles occur in the query. They
        contribute to the frequency and score only for that search.
        """
        postings = defaultdict(dict)
        for pos, term in enumerate(self.terms):
            fields = {
                "names": " ".join(_names(term)),
                "phrases": " ".join(term["phrases"]),
                "definition": term["definition"],
                "details": term["implementation"] + " " + term["tradeoff"],
            }
            for field, text in fields.items():
                for word in _stems(text):
                    matches = postings[word]
                    matches[pos] = max(matches.get(pos, (0, 0)), FIELDS[field])
        return postings

    @cached_property
    def _phrases(self):
        return [[_stems(text) for text in term["phrases"]] for term in self.terms]

    def _matches(self, query_words, runs):
        """Share static postings. Copy only those affected by game mentions."""
        matches = {word: self._postings.get(word, {}) for word in query_words}
        copied = set()
        for run in runs:
            for _, key, words in self._titles.get(run, ()):
                for word in words & query_words:
                    if word not in copied:
                        matches[word] = matches[word].copy()
                        copied.add(word)
                    for pos in self._linked.get(key, ()):
                        matches[word][pos] = max(matches[word].get(pos, (0, 0)), FIELDS["game"])
        return matches

    def search(self, query, limit=5, *, exclude=()):
        """Return up to `limit` (score, term) pairs, best first."""
        whole = _joined(query)
        if whole in self._titles:
            # A complete title is a lookup. "Dead Cells" should not suggest dead zones.
            positions = {
                pos for _, key, _ in self._titles[whole] for pos in self._linked.get(key, ())
            }
            if exclude:
                positions.difference_update(exclude)
            # Keep the game's own featured observations first as scoped examples accumulate.
            matches = sorted((self.terms[pos] for pos in positions),
                             key=lambda t: (bool(t.get("observations")), t["id"]))
            return [(100.0, term) for term in matches[:limit]]

        runs = _runs(query)
        query_words = _stems(query)
        content = query_words - WEAK_STEMS
        matches = self._matches(query_words, runs)
        game_matches = {pos for run in runs for _, key, _ in self._titles.get(run, ())
                        for pos in self._linked.get(key, ())}
        population = len(self.terms) - len(exclude)
        if exclude:
            # Drop direct glossary hits before estimating document frequency.
            # Never mutate the shared postings.
            matches = {word: {p: hit for p, hit in entries.items() if p not in exclude}
                       for word, entries in matches.items()}
        # Rare words identify a mechanic better than common ones such as "jump".
        weight = {
            word: 1 + math.log(population / len(hits)) if hits else UNKNOWN_WORD_WEIGHT
            for word, hits in matches.items()
        }
        total = sum(weight[word] for word in content)

        # A joined name like "hitstop" can match even with no common stems.
        named = defaultdict(list)
        for run in runs | {whole}:
            for pos, name in self._names.get(run, ()):
                named[pos].append(name)
        candidates = set(named)
        # Strength never exceeds 1. Skip common postings when even their
        # combined weight cannot qualify a term by itself. Score every word
        # for the remaining candidates, including names and borderline hits.
        skipped = 0.0
        for word in sorted(content, key=lambda w: len(matches[w]), reverse=True):
            share = (skipped + weight[word]) / total
            if share < MIN_RELEVANCE and not math.isclose(share, MIN_RELEVANCE):
                skipped += weight[word]
            else:
                candidates.update(matches[word])
        ranked = []
        for pos in candidates:
            if pos in exclude:
                continue
            score = evidence = 0.0
            for word in query_words:
                if pos not in matches[word]:
                    continue
                rank, strength = matches[word][pos]
                if word in content:
                    score += weight[word] * rank
                    evidence += weight[word] * strength
                else:
                    score += 0.2 * weight[word] * rank

            # A name used in the query counts by how much of the query it explains.
            if pos in named:
                exact = any(_joined(name) == whole for name in named[pos])
                explained = max(
                    sum(weight[word] for word in _stems(name) & content) for name in named[pos]
                )
                score += 10 + 40 * (1.0 if exact or not total else explained / total)
            elif not total or evidence / total < MIN_RELEVANCE:
                continue

            # Reward one phrase matching closely over words scattered across several.
            closest = 0.0
            for phrase_words in self._phrases[pos]:
                size = len(phrase_words) + len(query_words)
                if size:
                    closest = max(closest, 2 * len(phrase_words & query_words) / size)
            score += 30 * closest**2
            if (pos not in game_matches and pos not in named and len(content) >= 3
                    and self._phrases[pos] and closest < .5):
                # Isolated words from different fields can match a fragment of
                # a technical name without explaining the requested action.
                score *= .25 + 1.5 * closest
            ranked.append((round(score, 2), self.terms[pos]))

        ranked.sort(key=lambda item: (-item[0], item[1]["id"]))
        return [item for item in ranked if item[0] >= ranked[0][0] * MIN_SHARE_OF_BEST][:limit]

    def resolve(self, query):
        """Resolve as in resolve(), reusing this catalog's name and phrase indexes."""
        found = {"status": "none", "score": None, "term": None, "game": None, "suggestions": []}
        names = self._names.get(_joined(query))
        if names:
            term = self.terms[names[0][0]]
            return {**found, "status": "exact", "score": 100.0, "term": term}

        words = _stems(query)
        # Preserve game file order when several names fit after ignoring filler.
        titles = [(order, key) for run in _runs(query)
                  for order, key, stems in self._titles.get(run, ()) if words <= stems]
        if titles:
            _, key = min(titles)
            linked = sorted(
                (self.terms[i] for i in self._linked.get(key, ())), key=lambda t: t["id"]
            )
            return {**found, "status": "game", "game": key, "suggestions": linked}
        owners = self._owners.get(_phrase_key(query), ())
        mentioned = _mentioned_ids(query, self._mentions)
        several = len(owners) > 1 or len(mentioned) > 1
        if owners and not several:
            return {**found, "status": "match", "score": 100.0, "term": owners[0]}
        ranked = self.search(query, len(self.terms))
        if not ranked and not owners:
            return found
        if not several:
            best, term = ranked[0]
            clear = len(ranked) == 1 or ranked[1][0] < best * AMBIGUOUS_SHARE
            if best >= MIN_GRAPH_SCORE and clear:
                return {**found, "status": "match", "score": best, "term": term}
        suggestions = [term for _, term in ranked]
        if several:
            # Offer all named terms, even where the ranking drops one.
            ids = mentioned.union(t["id"] for t in owners)
            named = [term for term in self.terms if term["id"] in ids]
            suggestions.sort(key=lambda term: term["id"] not in ids)
            ranked_ids = {term["id"] for term in suggestions}
            missing = [term for term in named if term["id"] not in ranked_ids]
            suggestions = missing + suggestions
            return {**found, "status": "choices", "suggestions": suggestions[:max(5, len(named))]}
        return {**found, "status": "choices", "suggestions": suggestions[:5]}


def search(query, terms, games, limit=5):
    """Return up to `limit` (score, term) pairs, best first."""
    return LookupIndex(terms, games).search(query, limit)


def _term_named(query, terms):
    """Return the term whose complete name, id or alias is the query, or None."""
    whole = _joined(query)
    return next((term for term in terms if whole in map(_joined, _names(term))), None)


def _game_named(query, games):
    """Return the id of the game the query names and says nothing else about, or None.

    Conversational filler is ignored, so "like Hades" and "in Celeste" count.
    """
    words, runs = _stems(query), _runs(query)
    for key, game in games.items():
        if any(_joined(name) in runs and words <= _stems(name)
               for name in _game_names(key, game)):
            return key
    return None


def find_plan(query, terms, games):
    """Return the best (score, term) pair that has a plan, or None.

    Ranking covers every term, so a plan well below the best match is not
    offered just because it is the only one written.
    """
    term = _term_named(query, terms)
    if term:
        # A complete name asks for that term, never for a neighbour's plan.
        return (100.0, term) if "plan" in term else None
    key = _game_named(query, games)
    if key:
        # A game name alone cannot pick between several different mechanics.
        matches = [term for term in terms if key in term["examples"]]
        if len(matches) == 1 and "plan" in matches[0]:
            return 100.0, matches[0]
        return None
    ranked = search(query, terms, games, len(terms))
    for score, term in ranked:
        if "plan" in term and score >= max(MIN_PLAN_SCORE, ranked[0][0] * PLAN_SHARE_OF_BEST):
            # A one-word topic can be a perfect name match while missing the
            # requested behavior. Require more than that topic for a specific plan.
            content = _stems(query) - WEAK_STEMS
            if len(content) > 1:
                fields = [*_names(term), *term["phrases"], term["definition"],
                          term["implementation"], *term["plan"]["steps"], *term["plan"]["options"]]
                if not any(len(_stems(field) & content) >= 2 for field in fields):
                    continue
            return score, term
    return None


# --- Graph ------------------------------------------------------------------


def _mentioned(query, terms):
    """Ids of terms named in the query, ignoring names inside a longer matched name."""
    names = {_joined(name): term["id"] for term in terms for name in _names(term)}
    return _mentioned_ids(query, names)


def _mentioned_ids(query, names):
    # Keep the longest match at each start. A later match is nested only
    # if an earlier one reaches at least as far as its end.
    matches = {}
    for name, start, end in _word_spans(query):
        if name in names:
            matches[start] = (end, names[name])
    mentioned = set()
    furthest = 0
    for end, term_id in matches.values():
        if end > furthest:
            mentioned.add(term_id)
            furthest = end
    return mentioned


def _phrase_key(text):
    """Comparable form of a whole player phrase.

    Word order and every meaningful word count. Only articles, word endings and
    "when I land" against "on landing" are treated as the same.
    """
    text = re.sub(r"\bwhen im?\b", "on", " ".join(_words(text)))
    return tuple(_stem(word) for word in text.split() if word not in ("a", "an", "the"))


def _phrase_owners(query, terms):
    """Return the terms that have the complete query as an authored player phrase."""
    key = _phrase_key(query)
    return [term for term in terms if key and key in map(_phrase_key, term["phrases"])]


def resolve(query, terms, games):
    """Decide which single term a query means, without guessing.

    The status is one of
      exact    the query is a term's complete name, id or alias
      match    one term clearly fits the description, or alone has it as a player phrase
      game     the query is a game title; suggestions are all of its linked terms
      choices  matches are weak or too close together; suggestions are the best few
      none     nothing matches
    Only "exact" and "match" set a term.
    """
    return LookupIndex(terms, games).resolve(query)


def links_from(graph, term_id):
    """Return the term's stated outgoing links, in LINK_TYPES order then file order."""
    links = graph["nodes"].get(term_id, {}).get("links", [])
    return [
        {
            "source": term_id,
            "type": kind,
            "target": link["target"],
            "why": link["why"],
            "prerequisite": kind == "requires",
        }
        for kind in LINK_TYPES
        for link in links
        if link["type"] == kind
    ]


def explore(graph, root_id, depth):
    """Follow links breadth-first from the root.

    Return ({term id: distance}, edges). Each term is expanded once, so cycles end, but
    an edge back to a term already seen is still listed.
    """
    distance, edges, frontier = {root_id: 0}, [], [root_id]
    for level in range(1, depth + 1):
        reached = []
        for source in frontier:
            for link in links_from(graph, source):
                edges.append({**link, "depth": level})
                if link["target"] not in distance:
                    distance[link["target"]] = level
                    reached.append(link["target"])
        frontier = reached
    return distance, edges


def shortest_path(graph, start, goal):
    """Return the fewest links leading from start to goal, or None if there is no way."""
    arrived_by, queue = {start: None}, deque([start])
    while queue and goal not in arrived_by:
        for link in links_from(graph, queue.popleft()):
            if link["target"] not in arrived_by:
                arrived_by[link["target"]] = link
                queue.append(link["target"])
    if goal not in arrived_by:
        return None
    path = []
    while arrived_by[goal]:
        path.append(arrived_by[goal])
        goal = path[-1]["source"]
    return path[::-1]


# --- Commands ---------------------------------------------------------------


def _example(term, games, game_id):
    """Keep the game's identity and apply only this mechanic's evidence."""
    return {**games[game_id], **term.get("observations", {}).get(game_id, {})}


def _examples(term, games):
    return [{"id": game_id, **_example(term, games, game_id)} for game_id in term["examples"]]


def _expand(score, term, games):
    result = {**term, "examples": _examples(term, games), "score": score}
    result.pop("observations", None)
    return result


def _source_note(game):
    return " · ".join(filter(None, (game.get("kind"), game.get("locator"), f"reviewed {game['reviewed']}")))


def _print_source(game):
    print(f"    Source ({_source_note(game)}): {game['url']}")


def _summary(term):
    return {field: term[field] for field in ("id", "term", "definition")}


def _print_json(value):
    print(json.dumps(value, ensure_ascii=False, indent=2))


def _print_wrapped(text, indent="  ", hanging="  "):
    print(
        textwrap.fill(
            text,
            width=88,
            initial_indent=indent,
            subsequent_indent=indent + hanging,
            break_long_words=False,
            break_on_hyphens=False,
        )
    )


def _print_field(label, text):
    _print_wrapped(f"{label}: {text}")


def _print_list(label, items, numbered=False):
    print(f"  {label}:")
    for number, item in enumerate(items, 1):
        marker = f"{number}. " if numbered else "- "
        _print_wrapped(marker + item, "    ", " " * len(marker))


def command_search(args, terms, games):
    results = [
        _expand(score, term, games)
        for score, term in search(args.query, terms, games, args.limit)
    ]
    if args.json:
        _print_json({"query": args.query, "results": results})
        return
    if not results:
        print("No matching terms. Try describing the input, the moment or the result.")
    for number, result in enumerate(results, 1):
        if number > 1:
            print()
        print(f"{number}. {result['term']} [{result['id']}]")
        if result["aliases"]:
            _print_field("Also called", ", ".join(result["aliases"]))
        _print_field("Players say", "; ".join(result["phrases"]))
        _print_field("Definition", result["definition"])
        _print_field("Implementation", result["implementation"])
        _print_field("Tradeoff", result["tradeoff"])
        if result["related"]:
            _print_field("Related", ", ".join(result["related"]))
        for game in result["examples"]:
            _print_field(f"Example, {game['title']}", game["observation"])
            _print_source(game)
        _print_field("Reviewed", result["reviewed"])
        if "plan" in result:
            print(f"  Plan available: python gamedev.py plan {result['id']}")


def command_plan(args, terms, games):
    found = find_plan(args.query, terms, games)
    if not found:
        _print_no_plan(args, terms, games)
        return
    score, term = found
    by_id = {other["id"]: other for other in terms}
    components = [_summary(by_id[related]) for related in term["related"]]
    exact = _joined(args.query) in map(_joined, _names(term))
    alternatives = [] if exact else [
        {**_summary(other), "has_plan": "plan" in other}
        for _, other in search(args.query, terms, games, limit=4)
        if other["id"] != term["id"]
    ][:3]
    if args.json:
        result = {**_expand(score, term, games), "components": components}
        output = {"query": args.query, "results": [result]}
        if not exact:
            output["suggestions"] = alternatives
        _print_json(output)
        return
    plan = term["plan"]
    print(f"Plan: {term['term']} [{term['id']}]")
    print("  One possible build. Treat the numbers as starting points for playtesting.")
    _print_field("Definition", term["definition"])
    if not exact:
        print("  Suggested by word match. Check that the definition fits your situation.")
        if alternatives:
            _print_field("Also consider", ", ".join(t["term"] for t in alternatives))
    _print_field("Decide first", plan["question"])
    _print_list("Options", plan["options"])
    _print_list("Steps", plan["steps"], numbered=True)
    print("  Cases:")
    for case in plan["cases"]:
        _print_wrapped(f"- When: {case['when']}", "    ")
        _print_wrapped(f"Then: {case['then']}", "      ")
    _print_list("Exceptions and interrupts", plan["interrupts"])
    _print_list("Tests", plan["tests"])
    if components:
        _print_list("Components", [f"{part['term']} [{part['id']}]" for part in components])


def _print_no_plan(args, terms, games):
    """Offer ordinary terms, so a missing plan is not a dead end."""
    matches = [term for _, term in search(args.query, terms, games)]
    if args.json:
        suggestions = [{**_summary(term), "has_plan": "plan" in term} for term in matches]
        _print_json({"query": args.query, "results": [], "suggestions": suggestions})
        return
    print("No matching plan.")
    if not matches:
        print("No matching terms either. Try describing the input, the moment or the result.")
        return
    print("Closest terms instead:")
    for term in matches:
        label = "has its own plan" if "plan" in term else "no plan"
        _print_wrapped(f"- {term['term']} [{term['id']}] ({label}): {term['definition']}")
    print(f"For details: python gamedev.py search {matches[0]['id']}")


def _label(term):
    return f"{term['term']} [{term['id']}]"


def _graph_summary(term, graph):
    intent = graph["nodes"].get(term["id"], {}).get("intent")
    return {**_summary(term), "intent": intent, "has_plan": "plan" in term}


def _graph_root(found, by_id, games, graph, engine):
    """Everything known about the root term, with ids expanded into readable records."""
    term = found["term"]
    node = graph["nodes"].get(term["id"], {})
    linked = {link["target"] for link in links_from(graph, term["id"])}
    techniques = []
    for technique_id in node.get("techniques", []):
        technique = graph["techniques"][technique_id]
        engines = {
            name: technique["engines"][name] for name in ENGINES if engine in (None, name)
        }
        techniques.append(
            {"id": technique_id, "title": technique["title"], "proposal": True, "engines": engines}
        )
    return {
        **_expand(found["score"], term, games),
        "intent": node.get("intent"),
        "techniques": techniques,
        "tests": node.get("tests", []),
        # The neutral 'related' list, minus terms whose relationship is stated by a link.
        "also_related": [_summary(by_id[key]) for key in term["related"] if key not in linked],
    }


def _print_choices(query, found, games):
    """Explain why no term was picked and how to pick one."""
    if found["status"] == "none":
        print(f"No matching terms for {query!r}. "
              "Try describing the input, the moment or the result.")
        return
    if found["status"] == "game":
        game = games[found["game"]]
        print(game["title"])
        _print_field("Observed", game["observation"])
        _print_source(game)
        if not found["suggestions"]:
            print("No mechanics are linked to this game yet.")
            return
        print("Pick a linked term.")
    else:
        print(f"No single clear match for {query!r}. Pick the closest meaning:")
    for term in found["suggestions"]:
        _print_wrapped(f"- {_label(term)}: {term['definition']}")
    if found["suggestions"]:
        print(f"Then use its id, for example: python gamedev.py graph {found['suggestions'][0]['id']}")


def command_graph(args, terms, games, graph):
    by_id = {term["id"]: term for term in terms}
    found = resolve(args.query, terms, games)
    if args.to:
        _graph_path(args, found, resolve(args.to, terms, games), by_id, games, graph)
        return

    root = distance = None
    edges = []
    if found["term"]:
        root = _graph_root(found, by_id, games, graph, args.engine)
        distance, edges = explore(graph, root["id"], args.depth)
    if args.json:
        _print_json({
            "query": args.query,
            "status": found["status"],
            "depth": args.depth,
            "engine": args.engine,
            "graph_reviewed": graph["reviewed"],
            "root": root,
            "nodes": [
                {**_graph_summary(by_id[key], graph), "depth": steps,
                 "examples": _examples(by_id[key], games)}
                for key, steps in (distance or {}).items() if steps
            ],
            "edges": edges,
            "game": {"id": found["game"], **games[found["game"]]} if found["game"] else None,
            "suggestions": [_graph_summary(term, graph) for term in found["suggestions"]],
        })
    elif root:
        _print_graph(args, found, root, edges, by_id, games, graph)
    else:
        _print_choices(args.query, found, games)


def _neighbour_example(term_id, by_id, graph):
    """Return (link, neighbour) for the first directly linked term with a game example, or None.

    The term's own links come first, then links from other terms that point to it.
    """
    incoming = [
        link for source in graph["nodes"] for link in links_from(graph, source)
        if link["target"] == term_id
    ]
    for link in links_from(graph, term_id) + incoming:
        neighbour = by_id[link["target"] if link["source"] == term_id else link["source"]]
        if neighbour["examples"]:
            return link, neighbour
    return None


def _print_neighbour_example(root, by_id, games, graph):
    """Say that the term has no game example, then borrow one that is clearly labelled."""
    print(f"  No game example is recorded for {root['term']} itself.")
    found = _neighbour_example(root["id"], by_id, graph)
    if not found:
        print("  No directly linked term has one either.")
        return
    link, neighbour = found
    game = _example(neighbour, games, neighbour["examples"][0])
    source, target = by_id[link["source"]]["term"], by_id[link["target"]]["term"]
    _print_wrapped(f"Context from a linked term, {_label(neighbour)} "
                   f"({source} {LINK_TYPES[link['type']][1]} {target}):")
    _print_wrapped(f"{game['title']} illustrates {neighbour['term']}. "
                   f"{game['observation']}", "    ")
    _print_source(game)


def _print_graph(args, found, root, edges, by_id, games, graph):
    print(_label(root))
    if found["status"] == "match":
        print("  Suggested by word match. Check that the definition fits your situation.")
    if root["id"] not in graph["nodes"]:
        print("  This term has no graph entry yet, so only its vocabulary record is shown.")
    if root["intent"]:
        _print_field("Intent", root["intent"])
    _print_field("Definition", root["definition"])

    for kind, (heading, _) in LINK_TYPES.items():
        links = [edge for edge in edges if edge["depth"] == 1 and edge["type"] == kind]
        if links:
            _print_list(heading, [f"{_label(by_id[e['target']])}: {e['why']}" for e in links])

    _print_field("Implementation idea", root["implementation"])
    _print_field("Tradeoff", root["tradeoff"])
    if root["techniques"]:
        print("  Proposed techniques (adapt and verify in your project):")
        for technique in root["techniques"]:
            _print_wrapped(f"- {technique['title']}", "    ")
            if args.engine:
                advice = technique["engines"][args.engine]
                _print_wrapped(f"{ENGINES[args.engine]}: {advice['advice']}", "      ")
                print(f"        Docs: {advice['url']}")
        if not args.engine:
            print(f"    Add --engine {'|'.join(ENGINES)} for engine steps and docs.")
    elif args.engine:
        print("  No engine techniques are recorded for this term yet.")
    if root["tests"]:
        _print_list("Test", root["tests"])
    for game in root["examples"]:
        _print_field(f"Seen in {game['title']}", game["observation"])
        _print_source(game)
    if not root["examples"]:
        _print_neighbour_example(root, by_id, games, graph)

    source = None
    for edge in edges:
        if edge["depth"] == 1:
            continue
        if source is None:
            print("  Further links (read each from its own starting term):")
        if edge["source"] != source:
            source = edge["source"]
            print(f"    {_label(by_id[source])}")
        verb = LINK_TYPES[edge["type"]][1]
        _print_wrapped(f"- {verb} {_label(by_id[edge['target']])}: {edge['why']}", "      ")

    if root["also_related"]:
        _print_field("Also related, no outgoing graph link",
                     ", ".join(map(_label, root["also_related"])))
    if "plan" in root:
        print(f"  Plan available: python gamedev.py plan {root['id']}")


def _graph_path(args, found, target, by_id, games, graph):
    """Show how the query's term leads to the --to term, link by link."""
    start, goal = found["term"], target["term"]
    path = reverse = None
    if start and goal:
        path = shortest_path(graph, start["id"], goal["id"])
        if path is None:
            reverse = shortest_path(graph, goal["id"], start["id"])
    if args.json:
        _print_json({
            "query": args.query,
            "to": args.to,
            "query_status": found["status"],
            "to_status": target["status"],
            "graph_reviewed": graph["reviewed"],
            "root": _graph_summary(start, graph) if start else None,
            "target": _graph_summary(goal, graph) if goal else None,
            "path": path,
            "reverse_path": reverse,
            "suggestions": [_graph_summary(term, graph) for term in found["suggestions"]],
            "to_suggestions": [_graph_summary(term, graph) for term in target["suggestions"]],
        })
        return
    if not start or not goal:
        for query, side in ((args.query, found), (args.to, target)):
            if not side["term"]:
                _print_choices(query, side, games)
        return
    for query, side in ((args.query, found), (args.to, target)):
        if side["status"] == "match":
            print(f"Read {query!r} as {_label(side['term'])}. Check that this is what you meant.")
    if start is goal:
        print(f"Both names mean {_label(start)}.")
        return
    if path is None:
        print(f"No path from {_label(start)} to {_label(goal)}. "
              "The graph states no chain of links in that direction.")
        if reverse:
            print("There is a path the other way:")
            _print_hops(reverse, by_id)
            return
        print("They are not linked the other way either.")
        own = links_from(graph, start["id"])
        if own:
            targets = dict.fromkeys(link["target"] for link in own)
            _print_field(f"{start['term']} links to",
                         ", ".join(_label(by_id[key]) for key in targets))
        return
    print(f"Shortest path from {_label(start)} to {_label(goal)}:")
    _print_hops(path, by_id)


def _print_hops(path, by_id):
    for number, link in enumerate(path, 1):
        source, goal = by_id[link["source"]], by_id[link["target"]]
        verb = LINK_TYPES[link["type"]][1]
        _print_wrapped(f"{number}. {_label(source)} {verb} {_label(goal)}: {link['why']}",
                       "  ", "   ")
    if len(path) > 1:
        print("  Each reason covers one hop. The ends are not claimed to depend on each other.")


def command_check(args, terms, games, graph):
    print(f"OK: {len(terms)} terms and {len(games)} games.")
    if graph is None:
        print("No data/graph.json, so the graph command is unavailable.")
        return
    nodes = graph["nodes"]
    links = sum(len(node["links"]) for node in nodes.values())
    count = len(graph["techniques"])
    print(f"OK: graph with {len(nodes)} nodes, {links} links "
          f"and {count} {'technique' if count == 1 else 'techniques'}.")
    missing = [term["id"] for term in terms if term["id"] not in nodes]
    if missing:
        _print_wrapped(f"Note: terms without a graph entry: {', '.join(missing)}", "")
    used = {technique for node in nodes.values() for technique in node["techniques"]}
    unused = [technique for technique in graph["techniques"] if technique not in used]
    if unused:
        _print_wrapped(f"Note: techniques no term uses: {', '.join(unused)}", "")


def command_stale(args, terms, games, graph):
    records = [("term", term["id"], term["term"], term["reviewed"]) for term in terms]
    records += [("game", key, game["title"], game["reviewed"]) for key, game in games.items()]
    records += [("observation", f"{term['id']}/{key}", games[key]["title"], note["reviewed"])
                for term in terms for key, note in term.get("observations", {}).items()]
    if graph:
        records.append(("graph", "graph.json", "Knowledge graph", graph["reviewed"]))
    today = date.today()
    due = []
    for kind, key, name, reviewed in records:
        age = (today - date.fromisoformat(reviewed)).days
        if age >= args.days:
            due.append((reviewed, kind, key, name, age))
    if not due:
        print(f"Nothing is due: every entry was reviewed less than {args.days} days ago.")
        return
    print(f"{len(due)} due for review ({args.days} days or older), oldest first:")
    for reviewed, kind, key, name, age in sorted(due):
        print(f"  {reviewed}  {age:>4} days  {kind}  {key}  ({name})")


def _whole_number(minimum):
    def parse(text):
        try:
            value = int(text)
        except ValueError:
            value = minimum - 1
        if value < minimum:
            raise argparse.ArgumentTypeError(f"must be a whole number, {minimum} or more")
        return value

    return parse


def _query(text):
    if not _words(text):
        raise argparse.ArgumentTypeError("must contain at least one word")
    return text


def build_parser():
    parser = argparse.ArgumentParser(
        prog="gamedev.py", description="Look up and maintain local game development terms."
    )
    # Search and plan never read the graph, so a broken graph.json cannot stop them.
    parser.set_defaults(uses_graph=False)
    commands = parser.add_subparsers(dest="command", required=True)

    find = commands.add_parser("search", help="find terms from a plain-English description")
    find.add_argument("query", type=_query, help="description, term, alias or game title")
    find.add_argument("--limit", type=_whole_number(1), default=5, help="default: 5")
    find.add_argument("--json", action="store_true", help="print JSON")
    find.set_defaults(run=command_search)

    plan = commands.add_parser("plan", help="turn a described mechanic into a build plan")
    plan.add_argument("query", type=_query, help="description, term or alias")
    plan.add_argument("--json", action="store_true", help="print JSON")
    plan.set_defaults(run=command_plan)

    explain = commands.add_parser(
        "graph", help="show what a mechanic needs, affects and could be swapped for"
    )
    explain.add_argument("query", type=_query, help="description, term, alias or game title")
    explain.add_argument(
        "--depth", type=int, choices=(1, 2, 3), default=1,
        help="how many links to follow (default: 1; no effect with --to)",
    )
    explain.add_argument(
        "--engine", type=str.lower, choices=tuple(ENGINES),
        help="show engine steps for one engine (no effect with --to)",
    )
    explain.add_argument(
        "--to", type=_query, metavar="TERM", help="show the shortest chain of links to this term"
    )
    explain.add_argument("--json", action="store_true", help="print JSON")
    explain.set_defaults(run=command_graph, uses_graph=True)

    check = commands.add_parser("check", help="validate every record and link")
    check.set_defaults(run=command_check, uses_graph=True)

    stale = commands.add_parser("stale", help="list entries due for review")
    stale.add_argument("--days", type=_whole_number(0), default=180, help="default: 180")
    stale.set_defaults(run=command_stale, uses_graph=True)
    return parser


def main(argv=None, data_dir=DATA_DIR):
    args = build_parser().parse_args(argv)
    try:
        catalog = load(Path(data_dir))
        if args.uses_graph:
            catalog += (load_graph(Path(data_dir), catalog[0]),)
    except DataError as error:
        problems = error.problems
        shown = problems if args.command == "check" else problems[:5]
        for problem in shown:
            print(f"error: {problem}", file=sys.stderr)
        if len(shown) < len(problems):
            print(f"... and {len(problems) - len(shown)} more.", file=sys.stderr)
        if args.command != "check":
            print("Fix the data, then run: python gamedev.py check", file=sys.stderr)
        return 1
    if args.command == "graph" and catalog[-1] is None:
        print(f"error: graph.json: file not found at {Path(data_dir) / 'graph.json'}\n"
              "This copy has no graph data. The search and plan commands still work.",
              file=sys.stderr)
        return 1
    args.run(args, *catalog)
    return 0


if __name__ == "__main__":
    # Piped output on Windows otherwise uses a legacy code page and can crash.
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8")
    sys.exit(main())
