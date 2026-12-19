"""Command line access to the portable gameplay kit."""

import argparse
import json
from pathlib import Path

from . import TARGETS, find, show
from .bundle import preview
from .check import check
from .packs import PACKS
from .rules import catalog


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    search = commands.add_parser("find", help="search rule names, domains and output descriptions")
    search.add_argument("query", nargs="?", default="")
    search.add_argument("--limit", type=int, default=10)
    search.add_argument("--json", action="store_true")
    for action, help_text in (("show", "preview one port and example"), ("export", "write a new source file")):
        command = commands.add_parser(action, help=help_text)
        command.add_argument("id")
        command.add_argument("--engine", choices=TARGETS, required=True)
        if action == "export":
            command.add_argument("--out", type=Path, required=True, help="destination directory")
        else:
            command.add_argument("--json", action="store_true")
    bundle = commands.add_parser("bundle", help="prepare source files, integration notes and runnable tests")
    bundle.add_argument("ids", nargs="+", metavar="RULE")
    bundle.add_argument("--engine", choices=TARGETS, required=True)
    mode = bundle.add_mutually_exclusive_group(required=True)
    mode.add_argument("--out", type=Path, metavar="NEW_DIR")
    mode.add_argument("--json", action="store_true", help="preview all files without writing")
    test = commands.add_parser("check", help="execute example cases against native ports")
    test.add_argument("--engine", default="custom", choices=[*TARGETS, "all"])
    test.add_argument("--pack", choices=PACKS)
    test.add_argument("--id", help="check one rule")
    args = parser.parse_args(argv)
    try:
        if args.action == "find":
            entries = find(args.query, args.limit)
            if args.json:
                print(json.dumps(entries, indent=2))
            else:
                for entry in entries:
                    print(f"{entry['id']} [{entry['domain']}]  {entry['output']}")
                if not entries:
                    print("No matching rules.")
        elif args.action == "bundle":
            plan = preview(args.ids, args.engine)
            if args.json:
                print(json.dumps(plan, indent=2))
            else:
                args.out.mkdir(parents=True, exist_ok=False)
                for filename, content in plan["files"].items():
                    with (args.out / filename).open("x", encoding="utf-8", newline="\n") as stream:
                        stream.write(content)
                print(args.out / "README.md")
                print(*plan["steps"], sep="\n")
        elif args.action == "check":
            selected = catalog(args.pack)
            if args.id and args.id not in selected:
                raise ValueError(f"Unknown rule {args.id!r}")
            rules = [selected[args.id]] if args.id else list(selected.values())
            for engine in TARGETS if args.engine == "all" else [args.engine]:
                count = check(rules, engine)
                print(f"{engine} passed {count} cases across {len(rules)} implementations")
        else:
            entry = show(args.id, args.engine)
            if args.action == "export":
                path = args.out / entry["filename"]
                args.out.mkdir(parents=True, exist_ok=True)
                with path.open("x", encoding="utf-8") as stream:
                    stream.write(entry["code"])
                print(path)
            elif args.json:
                print(json.dumps(entry, indent=2))
                return
            else:
                print(entry["code"])
            print(entry["requires"], entry["integration"], entry["example"], sep="\n")
            print("Inputs in order", ", ".join(entry["inputs"]))
            for row in entry["cases"]:
                print("  ", row[:-1], "->", row[-1])
    except (OSError, ValueError, RuntimeError) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
