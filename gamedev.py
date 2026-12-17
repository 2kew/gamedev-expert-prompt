#!/usr/bin/env python3
"""Look up and maintain the local game development vocabulary in data/.

Standard library only, offline, and no cache: every run reads the files on disk.

    python gamedev.py search "jump just after walking off a ledge"
    python gamedev.py plan "slow down when I land after jumping"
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
from collections import Counter
from datetime import date, timedelta
from pathlib import Path
from urllib.parse import urlsplit

DATA_DIR = Path(__file__).resolve().parent / "data"

TERM_TEXT = ("id", "term", "definition", "implementation", "tradeoff", "reviewed")
TERM_LISTS = ("aliases", "phrases", "related", "examples")
PLAN_LISTS = {"options": 2, "steps": 1, "interrupts": 1, "tests": 2}  # Minimum entries.
PLAN_MIN_CASES = 2
GAME_TEXT = ("title", "observation", "url", "reviewed")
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
    for key, count in Counter(key for key, _ in pairs).items():
        if count > 1:
            raise ValueError(f"duplicate key {key!r}")
    return dict(pairs)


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
    """.split()
)
# Words that help choose between good matches but are not evidence on their own.
WEAK_WORDS = frozenset(
    """
    after again all always back before bit down even every just last more most never new not
    no off once one only out over right still two up until without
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


def _words(text):
    text = unicodedata.normalize("NFKD", text.casefold())
    text = "".join(char for char in text if not unicodedata.combining(char))
    return re.findall(r"[^\W_]+", re.sub("['’]", "", text))


def _stems(text):
    return {_stem(word) for word in _words(text) if word not in STOPWORDS}


def _joined(text):
    """Spacing-insensitive form, so 'hit stop', 'hit-stop' and 'hitstop' agree."""
    # Stemming each piece first removes the middle 'e' in e.g. 'dodge roll'.
    return "".join(_words(text))


def _runs(text, longest=10):
    """Every run of consecutive query words, in _joined form."""
    words = _words(text)
    return {
        "".join(words[start:end])
        for start in range(len(words))
        for end in range(start + 1, min(start + longest, len(words)) + 1)
    }


def _game_words(term, games, query, runs):
    """Title words of example games that the query really refers to.

    Titles are full of ordinary words ("Left 4 Dead"), so one shared word in a
    longer query does not count.
    """
    found = set()
    for game_id in term["examples"]:
        for name in _game_names(game_id, games[game_id]):
            words = _stems(name)
            if _joined(name) in runs or len(words & query) > 1:
                found |= words
    return found


def _names(term):
    return [term["term"], term["id"], *term["aliases"]]


def search(query, terms, games, limit=5):
    """Return up to `limit` (score, term) pairs, best first."""
    runs, whole = _runs(query), _joined(query)
    # A complete title is a lookup. "Dead Cells" should not suggest dead zones.
    titles = {
        key for key, game in games.items()
        if whole in map(_joined, _game_names(key, game))
    }
    if titles:
        matches = [term for term in terms if titles.intersection(term["examples"])]
        return [(100.0, term) for term in sorted(matches, key=lambda t: t["id"])[:limit]]

    query_words = _stems(query)
    content = query_words - {_stem(word) for word in WEAK_WORDS}

    indexed = []
    for term in terms:
        names = _names(term)
        fields = {
            "names": _stems(" ".join(names)),
            "game": _game_words(term, games, content, runs),
            "phrases": _stems(" ".join(term["phrases"])),
            "definition": _stems(term["definition"]),
            "details": _stems(term["implementation"] + " " + term["tradeoff"]),
        }
        indexed.append((term, names, fields))

    # Rare words identify a mechanic better than common ones such as "jump".
    frequency = Counter(
        word for _, _, fields in indexed for word in set().union(*fields.values())
    )
    weight = {
        word: 1 + math.log(len(terms) / frequency[word])
        if frequency[word]
        else UNKNOWN_WORD_WEIGHT
        for word in query_words
    }
    total = sum(weight[word] for word in content)

    ranked = []
    for term, names, fields in indexed:
        score = evidence = 0.0
        for word in query_words:
            matches = [FIELDS[name] for name, words in fields.items() if word in words]
            if not matches:
                continue
            rank, strength = max(matches)
            if word in content:
                score += weight[word] * rank
                evidence += weight[word] * strength
            else:
                score += 0.2 * weight[word] * rank

        # A name used in the query counts by how much of the query it explains.
        named = [name for name in names if _joined(name) in runs or _joined(name) == whole]
        if named:
            exact = any(_joined(name) == whole for name in named)
            explained = max(
                sum(weight[word] for word in _stems(name) & content) for name in named
            )
            score += 10 + 40 * (1.0 if exact or not total else explained / total)
        elif not total or evidence / total < MIN_RELEVANCE:
            continue

        # Reward one phrase matching closely over words scattered across several.
        closest = 0.0
        for phrase in term["phrases"]:
            phrase_words = _stems(phrase)
            size = len(phrase_words) + len(query_words)
            if size:
                closest = max(closest, 2 * len(phrase_words & query_words) / size)
        score += 30 * closest**2
        ranked.append((round(score, 2), term))

    ranked.sort(key=lambda item: (-item[0], item[1]["id"]))
    return [item for item in ranked if item[0] >= ranked[0][0] * MIN_SHARE_OF_BEST][:limit]


def find_plan(query, terms, games):
    """Return the best (score, term) pair that has a plan, or None.

    Ranking covers every term, so a plan well below the best match is not
    offered just because it is the only one written.
    """
    whole = _joined(query)
    for term in terms:
        # A complete name asks for that term, never for a neighbour's plan.
        if whole in map(_joined, _names(term)):
            return (100.0, term) if "plan" in term else None
    # Strip conversational filler around a reference ("like Hades", "in Celeste").
    # A game name alone cannot pick between several different mechanics.
    words, runs = _stems(query), _runs(query)
    for key, game in games.items():
        if any(_joined(name) in runs and words <= _stems(name)
               for name in _game_names(key, game)):
            matches = [term for term in terms if key in term["examples"]]
            if len(matches) == 1 and "plan" in matches[0]:
                return 100.0, matches[0]
            return None
    ranked = search(query, terms, games, len(terms))
    for score, term in ranked:
        if "plan" in term and score >= max(MIN_PLAN_SCORE, ranked[0][0] * PLAN_SHARE_OF_BEST):
            return score, term
    return None


# --- Commands ---------------------------------------------------------------


def _expand(score, term, games):
    examples = [{"id": game_id, **games[game_id]} for game_id in term["examples"]]
    return {**term, "examples": examples, "score": score}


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
            print(f"    Source (reviewed {game['reviewed']}): {game['url']}")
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


def command_check(args, terms, games):
    print(f"OK: {len(terms)} terms and {len(games)} games.")


def command_stale(args, terms, games):
    records = [("term", term["id"], term["term"], term["reviewed"]) for term in terms]
    records += [("game", key, game["title"], game["reviewed"]) for key, game in games.items()]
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

    check = commands.add_parser("check", help="validate every record and link")
    check.set_defaults(run=command_check)

    stale = commands.add_parser("stale", help="list entries due for review")
    stale.add_argument("--days", type=_whole_number(0), default=180, help="default: 180")
    stale.set_defaults(run=command_stale)
    return parser


def main(argv=None, data_dir=DATA_DIR):
    args = build_parser().parse_args(argv)
    try:
        terms, games = load(Path(data_dir))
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
    args.run(args, terms, games)
    return 0


if __name__ == "__main__":
    # Piped output on Windows otherwise uses a legacy code page and can crash.
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8")
    sys.exit(main())
