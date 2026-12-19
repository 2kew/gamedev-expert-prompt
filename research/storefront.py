"""Reproduce a selection of advertised game features from the pinned Steam snapshot.

Offline, standard library only. Pass the local games.csv path. Writes TSV to stdout.
For the exact snapshot, limits of the data and review process see docs/storefront.md.
"""
import argparse
import csv
import hashlib
import io
import json
import re
import sys
from collections import Counter
from pathlib import Path

REVISION = "6acd6844251afcc943146b3c8d482c9e571062fd"
DIGEST = "b1e863f73ed8ee8380811b785128f27ce19e139ac7583da8d014800e36546d44"
# Match a full category. Tags and descriptions are never used as a fallback.
FEATURES = {
    "Chat Speech-to-text": ("Speech-to-text", "transcription for voice chat"),
    "Chat Text-to-speech": ("Text-to-speech", "speech output for text chat"),
    "Narrated Game Menus": ("Menu narration", "spoken menu navigation"),
    "Valve Anti-Cheat enabled": ("Anti-cheat", "Valve Anti-Cheat"),
    "Commentary available": ("Commentary track", "a commentary track"),
    "HDR available": ("High dynamic range", "HDR output"),
    "Touch Only Option": ("Touch-only controls", "a touch-only way to play"),
    "LAN Co-op": ("LAN co-op", "cooperative play over a local network"),
    "LAN PvP": ("LAN play", "player competition over a local network"),
    "Subtitle Options": ("Subtitles", "adjustable subtitles"),
    "Adjustable Text Size": ("Text scaling", "a text size adjustment"),
    "Surround Sound": ("Surround sound", "surround audio"),
    "Keyboard Only Option": ("Keyboard accessibility", "a keyboard-only way to play"),
    "Mouse Only Option": ("Mouse-only controls", "a mouse-only way to play"),
    "Adjustable Difficulty": ("Adjustable difficulty", "a choice of difficulty"),
    "Custom Volume Controls": ("Separate volume controls", "separate volume adjustments"),
    "Tracked Controller Support": ("Motion controller", "tracked controllers"),
    "Cross-Platform Multiplayer": ("Cross-play", "multiplayer across platforms"),
    "Includes level editor": ("Level editor", "an included level editor"),
    "Steam Workshop": ("Mod support", "Steam Workshop integration for community content"),
    "Remote Play Together": ("Remote local multiplayer", "Remote Play Together for streaming local multiplayer"),
    "Online Co-op": ("Online co-op", "cooperative play over the internet"),
    "Online PvP": ("Online competitive multiplayer", "online competition between players"),
    "Steam Leaderboards": ("Leaderboard", "Steam leaderboards"),
    "Full controller support": ("Full controller support", "full controller support"),
    "Steam Cloud": ("Cloud synchronization", "Steam Cloud synchronization"),
    "Steam Achievements": ("Achievement", "Steam achievements"),
}
# Bounded coverage across features. Avoid a handful of heavily documented games
# dominating the sample. Do not interpret the frequencies as market shares.
MAX_PER_FEATURE = 260
MAX_PER_TITLE = 3
PREVIEW = re.compile(r"\b(?:benchmark|open alpha|closed alpha|tech test|early alpha|"
                     r"preview build|alpha build|pre-alpha|trial version)\b", re.I)
SKIP = re.compile(r"\b(?:playtest|sample|demo|teaser|trailer|test server|soundtrack|"
                  r"beta|prototype|dedicated server|dev test|harem|adult only|hentai|nsfw|porn|xxx)\b", re.I)
TITLE = re.compile(r"[A-Za-z0-9][A-Za-z0-9 ,.&+'!?:()/#™®’–-]{1,88}")


def candidates(rows, *, min_reviews=50):
    for row in rows:
        name = row["Name"]
        if (not TITLE.fullmatch(name) or SKIP.search(name) or name != name.strip()
                or row["Content descriptors"] or "://" in name
                or not re.fullmatch("[1-9][0-9]*", row["AppID"])):
            continue
        if (not row["Positive"].isdecimal() or int(row["Positive"]) < min_reviews
                or not row["About the game"].strip()
                or not re.fullmatch(r"[A-Z][a-z]{2} [0-9]{1,2}, (19[89][0-9]|20[01][0-9]|202[0-6])", row["Release date"])
                or not {"Single-player", "Multi-player"}.intersection(row["Categories"].split(","))):
            continue
        features = set(row["Categories"].split(",")) & FEATURES.keys()
        if "Steam Achievements" in features and (not row["Achievements"].isdecimal()
                                                or int(row["Achievements"]) <= 0):
            features.remove("Steam Achievements")
        if features:
            yield int(row["Positive"]), int(row["AppID"]), name, features, row["Achievements"]


def extract(rows, *, expanded=False):
    """Prefer well-attested released games. Keep only one edition per normalized title."""
    titles, apps = set(), set()
    groups = {key: [] for key in FEATURES}
    for popularity, app, title, keys, achievements in sorted(candidates(rows, min_reviews=10 if expanded else 50), key=lambda r: (-r[0], r[1])):
        if expanded and PREVIEW.search(title):
            continue
        name = re.sub("[^a-z0-9]", "", title.lower())
        if name in titles or app in apps:
            continue
        titles.add(name)
        apps.add(app)
        for key in keys:
            groups[key].append((app, title, achievements))
    counts = Counter()
    for key in sorted(groups, key=lambda k: len(groups[k])):
        term, feature = FEATURES[key]
        taken = 0
        for app, title, number in groups[key]:
            if counts[app] >= (6 if expanded else MAX_PER_TITLE):
                continue
            counts[app] += 1
            description = feature
            fields = "Categories / " + key
            if key == "Steam Achievements":
                fields += " and Achievements"
                description = f"{number} Steam achievement" + ("" if number == "1" else "s")
            yield (term, title, f"https://store.steampowered.com/app/{app}/",
                   f"Steam snapshot {REVISION[:8]}, AppID {app}, {fields}", "behavior",
                   f"The Steam listing for {title} advertises {description}.")
            taken += 1
            if not expanded and taken == MAX_PER_FEATURE:
                break


def verified_rows(snapshot):
    raw = Path(snapshot).read_bytes()
    if hashlib.sha256(raw).hexdigest() != DIGEST:
        raise ValueError("Wrong Steam snapshot. Check the revision and file hash.")
    with io.TextIOWrapper(io.BytesIO(raw), encoding="utf-8-sig", newline="") as stream:
        yield from csv.DictReader(stream)


def supplement(rows, directory):
    """Reproduce the December supplement without counting earlier pairs twice."""
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from gamedev import _joined
    original = ("localization-user-research", "multiplayer-communities", "storefront",
                "systems", "technology")
    seen = {(record["term"], _joined(record["game"]))
            for name in original
            for record in json.loads((directory / f"{name}.json").read_text(encoding="utf-8"))}
    for row in extract(rows, expanded=True):
        key = row[0], _joined(row[1])
        if key in seen:
            continue
        seen.add(key)
        yield dict(zip(("term", "game", "url", "locator", "kind", "observation"), row),
                   reviewed="2026-12-18")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("snapshot", type=Path)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--expanded", action="store_true",
                        help="use the broader 10-review cohort and up to six features per game")
    mode.add_argument("--supplement", action="store_true",
                      help="replay the reviewed additional pairs as UTF-8 JSON")
    args = parser.parse_args()
    sys.stdout.reconfigure(encoding="utf-8", newline="\n")
    if args.supplement:
        directory = Path(__file__).resolve().parents[1] / "vocabulary/evidence"
        records = supplement(verified_rows(args.snapshot), directory)
        print("[\n" + ",\n".join(json.dumps(e, ensure_ascii=False, separators=(",", ":"))
                                 for e in records) + "\n]")
        return
    for row in extract(verified_rows(args.snapshot), expanded=args.expanded):
        print("\t".join(row))


if __name__ == "__main__":
    main()
