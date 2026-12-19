"""Offline-first glossary and mechanics follow-up queue. See docs/quality.md."""

import argparse
from collections import Counter
import ipaddress
import json
from pathlib import Path
import re
import socket
import ssl
import subprocess
import sys
import tempfile
from urllib.parse import urlsplit

import gamedev
import proposals
import research
import vocabulary

ROOT = Path(__file__).resolve().parent
PRIORITY = {
    "possible_conflict": 100, "search_gap": 95, "invalid_source": 90,
    "source_review": 85, "duplicate_claim": 80, "weak_plan": 75,
    "duplicate_definition": 70, "name_overlap": 65, "missing_example": 60,
    "missing_plan": 40,
}


def plan_issues(plan):
    """Return structural and editorial leads for one mechanics bench plan."""
    problems = []
    gamedev._check_plan(plan, "plan", problems)
    if problems:
        return problems
    outcomes = {}
    for case in plan["cases"]:
        trigger, outcome = map(gamedev._fold, (case["when"], case["then"]))
        previous = outcomes.setdefault(trigger, outcome)
        if previous != outcome:
            problems.append("different outcomes for the same trigger")
        if trigger == outcome:
            problems.append("outcome repeats trigger")
    if len(outcomes) < len(plan["cases"]):
        problems.append("repeat trigger")
    if any(_weak(text) for text in plan["tests"] + [c["then"] for c in plan["cases"]]):
        problems.append("specify an observable result")
    if set(map(gamedev._fold, plan["steps"])) & set(map(gamedev._fold, plan["tests"])):
        problems.append("test repeats a setup step")
    return problems


def _weak(text):
    return gamedev._fold(text).strip(".!? ") in {
        "", "tbd", "todo", "test", "test it", "works", "it works", "looks good",
        "as expected", "works as expected", "check it", "verify", "ok", "pass",
    }


def _signature(text):
    # Preserve quantities, editions and conditions. Only opposite polarity of
    # otherwise matching wording is enough to raise a lead.
    words = re.findall(r"\w+(?:[.']\w+)*|[+%<>-]", text.casefold().replace("\u2019", "'"))
    negative = False
    result = []
    for word in words:
        if word in ("no", "not", "never", "cannot") or word.endswith("n't"):
            negative = True
            if word in ("cannot", "can't"):
                result.append("can")
            elif word.endswith("n't"):
                result.append(word[:-3])
        else:
            result.append(word)
    return tuple(result), negative


def _target(url):
    if (len(url) > 2048 or not url.isascii() or not gamedev._source_url(url)
            or "?" in url or "#" in url or "%" in url):
        return None
    parts = urlsplit(url)
    if not re.fullmatch(r"[/A-Za-z0-9._~+-]*", parts.path):
        return None
    return parts.hostname, parts.path or "/"


def _head(url):
    """One direct TLS request to a vetted IPv4 address. No redirect or body."""
    target = _target(url)
    if not target:
        return "blocked"
    host, path = target
    try:
        answers = socket.getaddrinfo(host + ".", 443, socket.AF_INET, socket.SOCK_STREAM)
        addresses = [ipaddress.IPv4Address(a[4][0]) for a in answers]
        if not addresses or any(not ip.is_global or ip.is_multicast or ip.is_reserved
                                or str(ip) == "168.63.129.16" for ip in addresses):
            return "blocked"
        context = ssl.create_default_context()
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            sock.settimeout(4)
            sock.connect((str(addresses[0]), 443))
            with context.wrap_socket(sock, server_hostname=host) as conn:
                conn.sendall(f"HEAD {path} HTTP/1.1\r\nHost: {host}\r\nConnection: close\r\n\r\n".encode("ascii"))
                with conn.makefile("rb", buffering=0) as stream:
                    line = stream.readline(512)
        match = re.fullmatch(rb"HTTP/1\.[01] ([1-5][0-9]{2})[^\r\n]*\r\n", line)
        return match[1].decode() if match else "unknown"
    except (OSError, ValueError):
        return "unknown"


def _probe(url):
    # Bound DNS, TLS and slow status lines together. Only a public URL goes
    # over stdin. No private feedback or catalog text goes to the worker.
    try:
        proc = subprocess.run(
            [sys.executable, "-B", "-c", "import quality,sys; print(quality._head(sys.stdin.read()))"],
            input=url, cwd=ROOT, capture_output=True, text=True, timeout=8, check=True,
        )
        return proc.stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return "unknown"


def _scan(terms, games, rows, *, online_host=None, sample=5, offset=0):
    """Collect public leads and finish all probes before accessing private feedback."""
    if not 1 <= sample <= 20 or offset < 0:
        raise ValueError("expected sample 1..20 and nonnegative offset")
    if online_host is not None and (not online_host or
            _target(f"https://{online_host}/") != (online_host, "/")):
        raise ValueError("supply one lowercase DNS hostname")
    queue = []
    names, definitions, claims, sources = {}, {}, {}, {}
    known, mechanics = set(), {}
    stats = dict(mechanics=len(terms), glossary=len(rows), observations=0,
                 ignored_gaps=0, covered_gaps=0, mirrored_claims=0, promoted=0)

    def add(kind, subject, detail):
        queue.append(dict(priority=PRIORITY[kind], kind=kind, subject=subject, detail=detail))

    def source(url, ref):
        if not gamedev._source_url(url):
            add("invalid_source", ref, "Review URL locally before use")
            return
        sources.setdefault(vocabulary.source_key(url), ref)

    def observation(concept, game, item, ref):
        stats["observations"] += 1
        source(item["url"], ref)
        words, negative = _signature(item["observation"])
        key = concept, gamedev._fold(game), words
        if not words:
            return
        variants = claims.setdefault(key, {})
        if negative in variants:
            previous, url = variants[negative]
            if (previous.startswith("mechanic/") and ref.startswith("glossary/")
                    and url == item["url"]):
                stats["mirrored_claims"] += 1
                variants[negative] = ref, url
            else:
                add("duplicate_claim", ref, previous)
        elif variants:
            add("possible_conflict", ref, variants[not negative][0])
        variants.setdefault(negative, (ref, item["url"]))

    def concept(record, ref, aliases, phrases):
        key = gamedev._joined(record["term"])
        definition = gamedev._fold(record.get("definition", "")).rstrip(".")
        mirror = key in mechanics and mechanics[key] == definition
        if mirror:
            stats["promoted"] += 1
        for name in dict.fromkeys(map(gamedev._joined, [record["term"], *aliases])):
            owner = names.setdefault(name, ref)
            if owner != ref and not (mirror and owner == names[key]):
                add("name_overlap", ref, owner)
        known.update(map(gamedev._joined, phrases))
        if definition and definitions.setdefault(definition, ref) != ref and not mirror:
            add("duplicate_definition", ref, definitions[definition])
        if not record.get("examples"):
            add("missing_example", ref, "Find a game, passage and scoped observation")
        return key

    for game_id, game in games.items():
        source(game["url"], "game/" + game_id)
    for term in terms:
        ref = "mechanic/" + term["id"]
        key = concept(term, ref, [term["id"], *term["aliases"]], term["phrases"])
        mechanics[key] = gamedev._fold(term["definition"]).rstrip(".")
        if term["examples"] and not term.get("observations"):
            add("missing_example", ref, "Add term-specific evidence for an existing game")
        if "plan" not in term:
            add("missing_plan", ref, "Design steps, interrupts and test cases")
        elif issues := plan_issues(term["plan"]):
            add("weak_plan", ref, ", ".join(issues))
        for game_id, item in term.get("observations", {}).items():
            observation(key, games[game_id]["title"], item, ref + "/" + game_id)
    for row in rows:
        ref = "glossary/" + row["term"]
        note = row.get("note", {})
        key = concept(row, ref, note.get("aliases", []),
                      [row["request"], *note.get("phrases", [])])
        if note:
            source(note["url"], ref)
        if (_weak(row.get("check", "")) or _weak(row.get("implementation", ""))
                or gamedev._fold(row["check"]) == gamedev._fold(row["implementation"])):
            add("weak_plan", ref, "Give a concrete change and a distinct observable check")
        for index, item in enumerate(row.get("examples", []), 1):
            observation(key, item["game"], item, f"{ref}/example/{index}")

    checks = []
    stats["sources"] = len(sources)
    stats["online_host"] = online_host
    stats["manual_only"] = sum(_target(url) is None for url in sources)
    if online_host is not None:
        candidates = sorted(url for url in sources if (target := _target(url))
                            and target[0] == online_host)
        stats["eligible"] = len(candidates)
        for url in candidates[offset:offset + sample]:
            status = _probe(url)
            checks.append(dict(subject=sources[url], status=status))
            if not status.startswith("2"):
                add("source_review", sources[url], "Verify manually after HEAD result " + status)
    known.update(names)
    return stats, checks, queue, known


def _report(root, include_gaps, stats, checks, queue, known):
    if include_gaps:
        for path in research._folder(Path(root).resolve(), "gaps").glob("*.json"):
            gap = research.GAP_ID.fullmatch(path.stem) and research._read_gap(path)
            if not gap:
                stats["ignored_gaps"] += 1
            elif gamedev._joined(gap[0]) in known:
                stats["covered_gaps"] += 1
            else:
                queue.append(dict(priority=PRIORITY["search_gap"], kind="search_gap", subject=path.stem,
                                  detail="Review consented wording for missing concept or synonym"))
    queue.sort(key=lambda q: (-q["priority"], q["subject"], q["detail"]))
    return dict(stats=stats, counts=dict(Counter(q["kind"] for q in queue)),
                checks=checks, queue=queue)


def audit(terms, games, rows, *, root=ROOT, include_gaps=False, online_host=None,
          sample=5, offset=0):
    """Inspect loaded records without modifying them. Return a JSON-ready report."""
    scan = _scan(terms, games, rows, online_host=online_host, sample=sample, offset=offset)
    return _report(root, include_gaps, *scan)


def run_cycle(root=ROOT, *, save=False, include_gaps=False, **options):
    """Reload both layers and optionally replace the local queue snapshot."""
    root = Path(root).resolve()
    terms, games = gamedev.load(root / "data")
    scan = _scan(terms, games, vocabulary.load(root / "vocabulary"), **options)
    if not save:
        return _report(root, include_gaps, *scan)

    # Serialize the gap read and replacement together so a writer cannot
    # restore an ID after a newer save has removed it.
    folder = research._folder(root, "quality")
    folder.mkdir(parents=True, exist_ok=True)
    lock = folder / ".queue.lock"
    try:
        proposals._write_new(lock, b"")
    except FileExistsError:
        raise research.Refused("Another save is active or interrupted. Check .local/quality/.queue.lock.", 1) from None
    try:
        report = _report(root, include_gaps, *scan)
        with tempfile.TemporaryDirectory(dir=folder) as tmp:
            staged = Path(tmp) / "queue.json"
            staged.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
            staged.replace(folder / "queue.json")
        return report
    finally:
        lock.unlink()


def main(argv=None, root=ROOT):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--include-gaps", action="store_true")
    parser.add_argument("--online-host", metavar="HOST", help="probe public citations on one exact DNS host")
    parser.add_argument("--sample", type=int, default=5)
    parser.add_argument("--offset", type=int, default=0)
    parser.add_argument("--save", action="store_true", help="replace .local/quality/queue.json")
    parser.add_argument("--limit", type=int, default=20, help="stdout queue length (default 20)")
    args = vars(parser.parse_args(argv))
    limit = args.pop("limit")
    if limit < 0:
        parser.error("limit must be nonnegative")
    try:
        report = run_cycle(root, **args)
    except (gamedev.DataError, research.Refused, OSError, ValueError) as error:
        print(error, file=sys.stderr)
        return 1
    print(json.dumps({**report, "queue": report["queue"][:limit]}, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
