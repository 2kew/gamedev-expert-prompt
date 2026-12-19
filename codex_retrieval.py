"""Request-free glossary for semantic lookup by the current Codex session.

No API key, model download, network client or transcript storage. The caller
selects by meaning from the menu and checks the selected records with show.
"""
import argparse
import json
from pathlib import Path
import sys

import gamedev
import vocabulary


def catalog(rows):
    """Project before sorting. IDs describe this snapshot, never source positions."""
    fields = ("term", "topic", "definition", "implementation", "check")
    entries = [[row[k] for k in fields] for row in rows if row.get("definition")]
    entries.sort(key=lambda r: (r[1].casefold(), r[0].casefold(), r[0]))
    return {f"{chr(65 + i // 1000)}{i % 1000:03}": row for i, row in enumerate(entries)}


def menu(records, keywords=()):
    """Match any literal substring in a topic or name. Always keep topic context."""
    filters = [w.casefold() for w in keywords]
    last = None
    for code, (term, topic, *_) in records.items():
        if filters and not any(w in term.casefold() or w in topic.casefold() for w in filters):
            continue
        if topic != last:
            yield "#" + topic
            last = topic
        yield f"{code} {term}"


def files(records):
    return {"menu.txt": "\n".join(menu(records)) + "\n",
            "corpus.json": json.dumps(records, ensure_ascii=False, indent=1)}


def export(directory, records, *, questions=None):
    """Create a fresh directory. Never update, mix or overwrite earlier snapshots."""
    contents = files(records)
    if questions is not None:
        contents["questions.txt"] = "".join(f"{i} {q}\n" for i, q in enumerate(questions, 1))
    directory.mkdir(parents=True, exist_ok=False)
    for name, content in contents.items():
        with (directory / name).open("x", encoding="utf8", newline="\n") as stream:
            stream.write(content)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    commands = parser.add_subparsers(dest="command", required=True)
    find = commands.add_parser("menu", help="browse all terms, optionally by topic or name fragments")
    find.add_argument("keywords", nargs="*")
    show = commands.add_parser("show", help="compare definitions, implementation ideas and checks")
    show.add_argument("ids", nargs="+")
    save = commands.add_parser("export", help="save the public concept menu and descriptions")
    save.add_argument("directory", type=Path)
    args = parser.parse_args(argv)
    try:
        records = catalog(vocabulary.load())
        if args.command == "menu":
            for line in menu(records, args.keywords):
                print(line)
        elif args.command == "show":
            if any(key not in records for key in args.ids):
                parser.error("unknown entry ID, use menu with the same catalog")
            print(json.dumps({k: records[k] for k in args.ids}, indent=2, ensure_ascii=False))
        else:
            export(args.directory, records)
    except (OSError, gamedev.DataError) as error:
        print(f"Cannot read or export the catalog. {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8")
    sys.exit(main())
