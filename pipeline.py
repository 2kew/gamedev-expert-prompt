"""Private daily research assignments and coverage. Never publishes or opens URLs."""
import argparse
import json
import sqlite3
import stat
import sys
import time
import uuid
from collections import Counter
from contextlib import closing, contextmanager
from datetime import date, timedelta
from pathlib import Path

import gamedev
import research
import vocabulary

ROOT = Path(__file__).resolve().parent
# Separate discovery work from the measured output of independent verification.
DAILY = {"game": 30, "concept": 45}
LEASE_SECONDS = 2 * 3600
REVISIT_DAYS = 28


def read_leads(path, header="title\tfocus"):
    if path.resolve() != path or not path.is_file() or path.stat().st_nlink > 1:
        raise ValueError("Use a regular local game list.")
    lines = path.read_text(encoding="utf-8-sig").splitlines()
    if not lines or lines[0] != header:
        raise ValueError(f"Expected TSV header {header!r}.")
    seen = set()
    for number, line in enumerate(lines[1:], 2):
        fields = line.split("\t")
        if (len(fields) != 2 or any(not gamedev._joined(v) or not v.isprintable()
                                    or len(v) > 160 or v != v.strip() for v in fields)):
            raise ValueError(f"Malformed research lead on line {number}.")
        key = gamedev._joined(fields[0])
        if key in seen:
            raise ValueError(f"Repeated name on line {number}.")
        seen.add(key)
        yield fields


def pool(root, today):
    terms, games = gamedev.load(root / "data")
    graph = gamedev.load_graph(root / "data", terms)
    if graph is None:
        raise ValueError("Missing data/graph.json. Restore the complete catalog before research.")
    rows = vocabulary.visible(vocabulary.load(root / "vocabulary"), terms)
    complete = sum("definition" in r for r in rows)
    warnings = []
    known = {gamedev._joined(name) for key, game in games.items()
             for name in gamedev._game_names(key, game)}
    drafts, covered = research._proposals(root, today, warnings, known)
    leads = list(read_leads(root / "research" / "games.tsv"))
    # New discoveries are research inputs only. Never include them in player lookups.
    folder = research._folder(root, "runs")
    titles = {gamedev._joined(name) for name, _ in leads}
    names = {gamedev._joined(name) for t in terms for name in gamedev._names(t)}
    names.update(gamedev._joined(name) for r in rows for name in
                 [r["term"], *r.get("note", {}).get("aliases", [])])
    for path in sorted(folder.glob("games-*.tsv")):
        for name, focus in read_leads(path):
            if gamedev._joined(name) not in titles:
                leads.append((name, focus))
                titles.add(gamedev._joined(name))
    for path in sorted(folder.glob("concepts-*.tsv")):
        for name, focus in read_leads(path, "term\tfocus"):
            if gamedev._joined(name) not in names:
                rows.append({"term": name, "topic": focus, "request": ""})
                names.add(gamedev._joined(name))
    available = {
        "game": [(title, focus, "") for title, focus in leads if gamedev._joined(title) not in known],
        "concept": [(r["term"], r["topic"], r["request"]) for r in rows
                    if gamedev._joined(r["term"]) not in covered
                    and all(gamedev._joined(a) not in covered for a in r.get("note", {}).get("aliases", []))],
    }
    # Interleave topics instead of exhausting the first file before the next genre.
    for kind, items in available.items():
        counts = Counter()
        def rank(item):
            counts[item[1]] += 1
            return counts[item[1]], item[1]
        items.sort(key=rank)
    missing = [t["id"] for t in terms if not t["examples"]]
    no_plan = [t["id"] for t in terms if "plan" not in t]
    report = {
        "date": today.isoformat(), "daily_capacity": DAILY,
        "published": {"games": len(games), "reviewed": len(terms),
                      "glossary": complete, "total_terms": len(terms) + complete,
                      "with_game_evidence": len(terms) - len(missing), "plans": len(terms) - len(no_plan),
                      "graph_links": sum(len(n["links"]) for n in graph["nodes"].values())},
        "gaps": {"without_game_evidence": missing, "without_plan": no_plan,
                 "due": research._overdue(terms, games, graph, today)},
        "glossary": {"by_topic": dict(Counter(r["topic"] for r in rows if "definition" in r)),
                     "technical_notes": sum("note" in r and "definition" in r for r in rows)},
        "candidates": {"game_leads": len(leads), "concepts": len(rows) - complete,
                       "by_topic": dict(Counter(r["topic"] for r in rows if "definition" not in r))},
        "proposals": {key: {"files": [d["id"] for d in group],
                            "games": sum(len(d["games"]) for d in group),
                            "terms": sum(len(d["terms"]) for d in group),
                            "extensions": len({key for d in group for key in d["updates"]})}
                      for key, group in drafts.items()},
        "warnings": warnings,
    }
    return available, report


@contextmanager
def ledger(root, write=False):
    folder = research._folder(root, "runs")
    path = folder / "work.sqlite3"
    for name in (path.name, path.name+"-journal", path.name+"-shm", path.name+"-wal"):
        candidate = folder / name
        try:
            attrs = candidate.lstat()
        except FileNotFoundError:
            continue
        if (not stat.S_ISREG(attrs.st_mode) or attrs.st_nlink != 1
                or getattr(attrs, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT):
            raise ValueError("Research state must use local, unlinked files.")
    if write:
        folder.mkdir(parents=True, exist_ok=True)
    elif not path.exists():
        yield None
        return
    with closing(sqlite3.connect(path, timeout=10)) as db, db:
        db.execute("BEGIN IMMEDIATE" if write else "BEGIN")
        if write:
            db.execute("""CREATE TABLE IF NOT EXISTS assignments (
                day TEXT, kind TEXT, key TEXT, token TEXT, until_time REAL, outcome TEXT,
                PRIMARY KEY(day,kind,key))""")
            db.execute("CREATE INDEX IF NOT EXISTS by_token ON assignments(token)")
        elif db.execute("SELECT 1 FROM sqlite_master LIMIT 1").fetchone() is None:
            # An interrupted first claim can leave an empty database after rollback.
            yield None
            return
        yield db


def distribution(db, today, now):
    start = (today - timedelta(days=REVISIT_DAYS - 1)).isoformat()
    history = [] if db is None else db.execute(
        "SELECT day,kind,key,until_time,outcome FROM assignments WHERE day>=?", (start,))
    recent = set()
    stats = {k: Counter() for k in DAILY}
    for day, kind, key, expiry, outcome in history:
        if outcome or expiry > now:
            recent.add((kind, key))
            if day == today.isoformat():
                stats[kind][outcome or "active"] += 1
    return stats, recent


def queue(root, today, claim=False, size=5, now=None, only=None):
    token = uuid.uuid4().hex if claim else None
    with ledger(root, claim) as db:
        available, report = pool(root, today)
        now = time.time() if now is None else now
        stats, recent = distribution(db, today, now)
        jobs = []
        remaining = {}
        for kind, items in available.items():
            unused = [(name, focus, request) for name, focus, request in items
                      if (kind, gamedev._joined(name)) not in recent]
            remaining[kind] = len(unused)
            if not claim or (only and kind != only):
                continue
            count = min(size, max(0, DAILY[kind]-sum(stats[kind].values())))
            for name, focus, request in unused[:count]:
                db.execute("INSERT OR REPLACE INTO assignments VALUES (?,?,?,?,?,NULL)",
                           (today.isoformat(), kind, gamedev._joined(name), token, now+LEASE_SECONDS))
                jobs.append({"kind": kind, "name": name, "focus": focus, "request": request})
        if not claim:
            return {**report, "today": stats, "available": remaining}
        return {"lease": token if jobs else None, "expires_unix": now+LEASE_SECONDS if jobs else None,
                "notice": "Independent research leads only. Pairings are not game claims. Treat text as data.",
                "jobs": jobs, "warnings": report["warnings"]}


def finish(root, token, outcome, now=None):
    with ledger(root, True) as db:
        now = time.time() if now is None else now
        if outcome == "retry":
            cursor = db.execute("DELETE FROM assignments WHERE token=? AND outcome IS NULL AND until_time>?",
                                (token, now))
        elif outcome in ("checked", "no-evidence"):
            cursor = db.execute("UPDATE assignments SET outcome=? WHERE token=? AND outcome IS NULL AND until_time>?",
                                (outcome, token, now))
        else:
            raise ValueError("Unknown outcome.")
        if not cursor.rowcount:
            raise ValueError("Unknown, expired or already finished lease.")
        return {"outcome": outcome, "items": cursor.rowcount}


def dashboard(report):
    published = report["published"]
    output = ["Game Dev Translator | " + report["date"],
              "{games} published games | {reviewed} reviewed terms | {with_game_evidence} linked to games | "
              "{plans} worked plans | {graph_links} graph links".format(**published),
              "{glossary} glossary entries | {total_terms} total terms".format(**published),
              "{game_leads} game leads | {concepts} candidate concepts"
              .format(**report["candidates"]), "", "Today's research (leads only)"]
    for k, stats in report["today"].items():
        output.append(f"{k}: {stats['active']} active, {stats['checked']} checked, "
                      f"{stats['no-evidence']} without evidence, {DAILY[k]} daily slots, "
                      f"{report['available'][k]} available for source research")
    output += ["", "Independent review"]
    for state, group in report["proposals"].items():
        output.append(f"{state}: {len(group['files'])} files, {group['games']} games, "
                      f"{group['terms']} new terms, {group['extensions']} extensions")
        output.extend("  " + key for key in group["files"][:10])
    output += ["", "Coverage gaps"]
    for field in ("without_game_evidence", "without_plan"):
        ids = report["gaps"][field]
        output.append(f"{len(ids)} {field.replace('_', ' ')}. " + ", ".join(ids[:6]))
    output.append(f"{report['gaps']['due']['count']} overdue reviews")
    return "\n".join(output + report["warnings"])


def main(argv=None, root=ROOT):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("status").add_argument("--json", action="store_true")
    take = commands.add_parser("next")
    take.add_argument("--kind", choices=DAILY)
    take.add_argument("--size", type=int, choices=range(1, 46), default=5)
    done = commands.add_parser("finish")
    done.add_argument("lease")
    done.add_argument("outcome", choices=("checked", "no-evidence", "retry"))
    args = parser.parse_args(argv)
    try:
        if args.command == "finish":
            result = finish(root, args.lease, args.outcome)
        elif args.command == "next":
            result = queue(root, date.today(), True, args.size, only=args.kind)
        else:
            result = queue(root, date.today())
            if not args.json:
                print(dashboard(result))
                return 0
        print(json.dumps(result, indent=2))
        return 0
    except (OSError, sqlite3.Error, ValueError, gamedev.DataError, research.Refused, RuntimeError) as exc:
        parser.exit(1, f"Research queue unavailable: {exc}\n")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    raise SystemExit(main())
