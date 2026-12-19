"""Read documented game behavior offline. See docs/profiles.md."""
import argparse
import json
from pathlib import Path
import re
import sys
import stat

import gamedev
import vocabulary

DEFAULT = Path(__file__).resolve().parent / "profiles" / "games.json"
AREAS = ("movement", "combat", "ai", "graphics", "animation/camera", "audio",
         "progression", "level design", "ui", "systems")
SUPPORT = "https://support.activision.com/sekiro/articles/"
MECHANICS = SUPPORT + "sekiro-shadows-die-twice-game-mechanics"
PROSTHETIC = SUPPORT + "using-the-shinobi-prosthetic-in-sekiro-shadows-die-twice"


def _plain(text):
    return (isinstance(text, str) and 0 < len(text) <= 600 and text == text.strip()
            and gamedev._printable(text) and not gamedev.MARKUP.search(text)
            and not re.search(r"(?i)://|www\.|[<>]|(?:javascript|data):", text))


def validate(rows):
    if not isinstance(rows, list) or not rows:
        raise ValueError("Expected a nonempty list of profiles.")
    apps, games = set(), set()
    for i, row in enumerate(rows, 1):
        if (not isinstance(row, dict) or row.keys() != {
                "game", "appid", "facts", "unknown", "scope", "analysis", "decision", "genres", "aliases"}
                or type(row["appid"]) is not int or row["appid"] <= 0
                or row["appid"] in apps or not _plain(row["game"])
                or gamedev._joined(row["game"]) in games
                or not _plain(row["scope"]) or not isinstance(row["facts"], list)
                or not _plain(row["decision"]) or not row["decision"].endswith("?")
                or len(row["facts"]) < 10
                or any(not isinstance(row[key], list) or not all(map(_plain, row[key]))
                       or len(set(row[key])) != len(row[key]) for key in ("analysis", "genres", "aliases"))
                or not row["genres"] or len(row["analysis"]) != 3):
            raise ValueError(f"Invalid or duplicate profile #{i}.")
        apps.add(row["appid"])
        games.add(gamedev._joined(row["game"]))
        allowed = {f"https://store.steampowered.com/app/{row['appid']}/"}
        if row["appid"] == 814380:
            allowed.update((MECHANICS, PROSTHETIC))
        areas, observations, terms = set(), set(), set()
        for fact in row["facts"]:
            if (not isinstance(fact, dict) or fact.keys() != {
                    "area", "term", "observation", "url", "locator"}
                    or not all(_plain(fact[k]) for k in ("area", "term", "observation", "locator"))
                    or fact["area"] not in AREAS or not isinstance(fact["url"], str)
                    or fact["url"] not in allowed or fact["observation"] in observations
                    or fact["term"] in terms):
                raise ValueError(f"Invalid or duplicate fact in profile #{i}.")
            areas.add(fact["area"])
            observations.add(fact["observation"])
            terms.add(fact["term"])
        if len(areas) < 4 or row["unknown"] != [a for a in AREAS if a not in areas]:
            raise ValueError(f"Invalid area coverage in profile #{i}.")
    return rows


def load(path=DEFAULT):
    path = Path(path)
    if path.as_posix().replace("\\", "/").startswith("//"):
        raise ValueError("Expected a local file. UNC paths are unsupported.")
    for folder in reversed(path.absolute().parents):
        info = folder.lstat()
        if (not stat.S_ISDIR(info.st_mode)
                or getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT):
            raise ValueError("Expected local directories without links.")
    problems = []
    if not vocabulary._local_file(path, problems):
        raise ValueError("; ".join(problems))
    return validate(json.loads(path.read_text(encoding="utf-8")))


_WORD = re.compile(r"[^\W_]+")
_COMMON = set("a an the to and of in how what is my it do does you on this game play with can me why for us i".split())
# Outside an explicit title or alias, require a recognizable boundary. Treat
# unknown words immediately after a name as a possible unlisted subtitle.
_AFTER_TITLE = set("""
    and or vs versus with without in on from for as about by to like than while but using
    is are was has have does do can should would work works play plays feel feels handle
    use make get keep teach show reward balance support differ compare manage let allow
    implement build create combine model represent generate change simulate affect
    so such more different hard difficult responsive fun unique good special interesting
    gameplay mechanics combat controls movement graphics design progression systems
""".split())


def _tokens(text):
    return tuple(_WORD.findall(text.casefold()))


def _matches(query, rows):
    """Rank title fragments for search and retain the matched spans for identification."""
    words = list(_WORD.finditer(query))
    q = tuple(word[0].casefold() for word in words)
    if not q:
        return []
    found, mentions = {}, []
    fragment = " " + " ".join(q) + " " if not _COMMON.issuperset(q) else None
    for row in rows:
        appid = row["appid"]
        if q == (str(appid),):
            return [(-1, row, None)]
        for priority, name in enumerate((row["game"], *row.get("aliases", ()))):
            parts = _tokens(name)
            if not parts:
                continue
            if q == parts:
                score = 1 if priority else 0
            elif fragment and len(q) < len(parts) and fragment in " " + " ".join(parts) + " ":
                score = 2
            else:
                if len(parts) < len(q) and not _COMMON.issuperset(parts):
                    for i, word in enumerate(q):
                        if word == parts[0] and q[i:i + len(parts)] == parts:
                            mentions.append((i, i + len(parts), row, bool(priority)))
                continue
            if appid not in found or score < found[appid][0]:
                found[appid] = (score, row, None)

    # Resolve nested titles before checking the next word. Otherwise a rejected
    # sequel of a long name can still match a shorter alias inside that name.
    for start, end, row, alias in mentions:
        if any(a <= start and b >= end and (a, b) != (start, end) for a, b, *_ in mentions):
            continue
        if end < len(q):
            gap = query[words[end - 1].end():words[end].start()]
            if not (q[end] in _AFTER_TITLE or (gap in ("'", "’") and q[end] == "s")
                    or "," in gap or "?" in gap):
                continue
        found.setdefault(row["appid"], (3, row, (words[start], words[end - 1], alias)))

    def rank(match):
        score, row, _ = match
        name = row["game"].casefold()
        return score, -len(name) if score == 3 else len(name), name
    return sorted(found.values(), key=rank)


def search(query, rows, limit=5):
    """Prefer exact title or AppID, then a title fragment or a title inside a question."""
    if limit < 1:
        return []
    matches = _matches(query, rows)
    if limit == 1 and len(matches) > 1 and matches[0][0] == matches[1][0] == 1:
        return []  # A shared alias has no single best result.
    return [row for _, row, _ in matches[:limit]]


def identify(query, rows):
    """Attach one exact title or unambiguous game question to an answer."""
    matches = _matches(query, rows)
    if not matches:
        return None
    score, row, hit = matches[0]
    if score <= 1:
        return row if len(matches) == 1 or matches[1][0] > score else None
    if not hit or len(matches) > 1 or not re.search(r"\b(?:what|why|how|explain|analy[sz]e|describe)\b", query, re.I):
        return None
    first, last, alias = hit
    context = query[:first.start()] + " " + query[last.end():]
    if re.search(r"\b(?:no|not|never|without|avoid|except)\b|n['’]t", context, re.I):
        return None
    # Avoid treating ordinary phrases such as "how does my squad move"
    # as requests for a game named Squad.
    if first is not last or alias or (not first[0].islower() and
            re.search(r"\b(?:in|does|is|makes|about|from|explain|analy[sz]e|describe)\s+$",
                      query[:first.start()], re.I)):
        return row
    return None


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("query", help="Title, title words or Steam AppID")
    parser.add_argument("--file", type=Path, default=DEFAULT)
    parser.add_argument("--limit", type=int, default=5)
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    if args.limit < 1:
        parser.error("--limit must be positive")
    try:
        result = search(args.query, load(args.file), args.limit)
    except (OSError, ValueError) as exc:
        print(exc, file=sys.stderr)
        return 1
    if args.json:
        print(json.dumps(result, indent=2))
        return 0
    if not result:
        print("No matching game profile.")
    for row in result:
        print(row["game"], f"({row['appid']})")
        print(row["decision"])
        print(row["scope"])
        for fact in row["facts"]:
            print(f"- [{fact['area']}] {fact['term']} — {fact['observation']}")
            print(" ", fact["locator"], fact["url"])
        if row["unknown"]:
            print("Unknown areas include " + ", ".join(row["unknown"]) + ".")
        for note in row["analysis"]:
            print(note)
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())
