"""Check reviewed publisher passage locators against the pinned CSV offline.

No keyword inference. Verification checks the identity and location of the
cited text. Read the selected passage in context to assess its meaning.
"""
import argparse
from collections import defaultdict
import json
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import profiles
from storefront import REVISION, verified_rows

SPAN = re.compile(r"Steam snapshot " + REVISION[:8] + r", AppID ([1-9]\d*), About the game \[(\d+),(\d+)\)")


def citations(records, patterns):
    for row in records:
        for fact in row["facts"]:
            if fact["url"] not in (profiles.MECHANICS, profiles.PROSTHETIC):
                yield row["appid"], row["game"], fact
    for example in patterns:
        match = re.fullmatch(r"https://store\.steampowered\.com/app/([1-9]\d*)/", example["url"])
        if not match:
            raise ValueError("Expected a Steam listing URL for a gameplay pattern.")
        app = match[1]
        yield int(app), example["game"].removesuffix(f" (Steam {app})"), example


def audit(rows, records, patterns=()):
    pending = defaultdict(list)
    for app, title, note in citations(records, patterns):
        match = SPAN.fullmatch(note["locator"])
        if not match or int(match[1]) != app or note["url"] != f"https://store.steampowered.com/app/{app}/":
            raise ValueError(f"Invalid publisher locator for {app}")
        pending[app].append((title, int(match[2]), int(match[3])))
    if not pending:
        raise ValueError("No Steam passages to audit.")
    count = 0
    for row in rows:
        app = int(row["AppID"])
        if app not in pending:
            continue
        body = row["About the game"]
        for title, start, end in pending.pop(app):
            if row["Name"].replace("\ufe0f", "").replace("\xa0", " ") != title:
                raise ValueError(f"Title mismatch for {app}")
            if not (0 <= start < end <= len(body) and body[start:end].strip()):
                raise ValueError(f"Invalid text range for {app}")
            count += 1
    if pending:
        raise ValueError(f"Missing publisher listing for {min(pending)}")
    return count


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("snapshot", type=Path)
    args = parser.parse_args()
    path = ROOT / "vocabulary/evidence/patterns.json"
    examples = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(examples, list) or not examples:
        parser.error("The gameplay evidence file is empty or invalid.")
    records = profiles.load()
    manual = sum(fact["url"] in (profiles.MECHANICS, profiles.PROSTHETIC)
                 for record in records for fact in record["facts"])
    count = audit(verified_rows(args.snapshot), records, examples)
    print(f"Excluded {manual} support article citations. Review those against the articles separately.")
    print(f"Checked {count} publisher passage locations. Semantic review is separate.")


if __name__ == "__main__":
    main()
