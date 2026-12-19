"""Review one private packet of game examples, then publish a verified addition.

See docs/evidence.md. This authorizes no external access by itself.
"""
import argparse
from datetime import date
import json
from pathlib import Path
import subprocess

import autopublish as auto
from autopublish import require
import batches
import gamedev
import proposals
import vocabulary


ROOT = Path(__file__).resolve().parent
QUEUE = Path(".local/runs")
PUBLIC = Path("vocabulary/evidence")
GRANT = "glossary-publication.json"


def encode(value):
    return (json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True) + "\n").encode()


def snapshot(root, omit=None):
    """Bind the original glossary, notes and every other publication, including on Windows."""
    folder = root / "vocabulary"
    batches._check_path(folder, directory=True)
    paths = [*folder.glob("*.md"), *folder.glob("notes.json"), *vocabulary.evidence_paths(folder)]
    try:
        batches._check_path(root / "research", directory=True)
    except FileNotFoundError:
        pass  # Older catalogs have no research directory.
    else:
        paths.extend((root / "research").glob("atlas.json"))
    files = {}
    for path in paths:
        if path != omit:
            batches._check_path(path)
            files[path.relative_to(root).as_posix()] = path.read_bytes().replace(b"\r\n", b"\n")
    return proposals._data_digest(files)


def directory(root):
    for folder in (root / ".local", root / QUEUE):
        batches._check_path(folder, directory=True)
    return root / QUEUE


def load_packet(root, name):
    require(len(name) <= 72 and gamedev.KEBAB.fullmatch(name), "Expected a lowercase packet slug.")
    path = directory(root) / f"evidence-{name}.json"
    raw = proposals._read_local(path)
    packet = proposals._parse(raw, path.name)
    require(packet.keys() == {"records"}, "Expected only a records array.")
    records = packet["records"]
    require(isinstance(records, list) and 1 <= len(records) <= 45, "Supply 1 to 45 observations.")
    base = snapshot(root)
    rows = vocabulary.load(root / "vocabulary")
    vocabulary.attach_examples(rows, records)
    require(len({r["game"] for r in records}) <= 30, "At most 30 game titles per packet.")
    require(all(date.fromisoformat(r["reviewed"]) <= date.today() for r in records),
            "Do not claim a future review.")
    output = encode(records)
    target = PUBLIC / ("batch-" + proposals._sha256(output) + ".json")
    require(not (root / target).exists(), "That packet is already published.")
    inputs = {"draft": proposals._sha256(raw), "glossary": base, "target": target.as_posix(),
              "catalog": proposals._data_digest(batches._snapshot(root))}
    digest = proposals._sha256(encode(inputs))
    return inputs, digest, records


def review_file(root, digest):
    return directory(root) / f"verdict-{digest}.json"


def review(root, name, expected, verdict, note):
    with proposals._locked(directory(root), ".evidence.lock"):
        _, digest, records = load_packet(root, name)
        require(digest == expected, "Packet or catalog changed since review.")
        require(note.strip() and note.isprintable() and len(note) <= 2000, "Supply a plain review note.")
        require(verdict in ("approve", "reject"), "Invalid verdict.")
        # A rejected observation stays rejected even if moved to a different batch.
        decision = review_file(root, digest)
        if decision.exists() and verdict == "reject":
            # The final reviewer may veto a first approval. Preserve both decisions.
            decision = directory(root) / f"withdrawn-{digest}.json"
        require(not decision.exists(), "An immutable decision already exists for this packet.")
        denials = rejection_files(root, records)
        if verdict == "reject":
            for denial in denials:
                if not denial.exists():
                    proposals._write_new(denial, encode({"rejected": digest}))
        else:
            require(not any(p.exists() for p in denials), "An observation was rejected.")
        proposals._write_new(decision, encode(
            dict(verdict=verdict, note=note, digest=digest, reviewed=date.today().isoformat())))


def rejection_files(root, records):
    folder = directory(root)
    return [folder / ("rejected-" + proposals._sha256(encode(vocabulary._claim(r["term"], r))) + ".json")
            for r in records]


def approved(root, digest, records):
    require(not any(p.exists() for p in rejection_files(root, records)), "An observation was rejected.")
    path = review_file(root, digest)
    require(path.exists(), "No current approval for this packet.")
    raw = proposals._read_local(path)
    record = proposals._parse(raw, path.name)
    try:
        reviewed = date.fromisoformat(record["reviewed"])
    except (KeyError, ValueError, TypeError):
        raise ValueError("Invalid evidence review date.") from None
    require(record.keys() == {"verdict", "note", "digest", "reviewed"}
            and record["verdict"] == "approve" and record["digest"] == digest
            and gamedev._is_text(record["note"]) and gamedev._is_text(record["reviewed"])
            and reviewed <= date.today(), "Invalid evidence review.")
    return proposals._sha256(raw), record


def preview(root, name, *, require_review=True):
    inputs, digest, records = load_packet(root, name)
    result = {"inputs": inputs, "packet_sha256": digest, "records": records}
    if require_review:
        review_hash, result["review"] = approved(root, digest, records)
        result["batch_sha256"] = proposals._sha256(encode([digest, review_hash]))
    return result


def permit(root, policy):
    path = root / ".local" / GRANT
    require(path.exists() and proposals._read_local(path) == encode(policy),
            "Glossary publication is disabled for this grant.")


def publish(root, name, digest):
    """Share the existing grant, publication lock, isolated tests and Git safeguards."""
    policy = auto.active(root)
    permit(root, policy)
    destination = auto.destination_for(root, policy)
    base = auto.git(root, "rev-parse", "HEAD").decode().strip()
    ref = auto.preflight(root, base, policy)
    with proposals._locked(root / ".local", "catalog-publication.lock"):
        packet = preview(root, name)
        require(digest == packet["batch_sha256"], "Combined evidence verdict does not match.")
        inputs = packet["inputs"]
        target = root / inputs["target"]
        output = encode(packet["records"])
        guide = root / auto.GUIDE
        batches._check_path(guide.parent, directory=True)
        batches._check_path(guide)
        old = guide.read_bytes()

        def supplement(copy):
            require(snapshot(copy) == inputs["glossary"], "Glossary differs from committed files.")
            path = copy / inputs["target"]
            path.parent.mkdir(exist_ok=True)
            proposals._write_new(path, output)

        built = auto.exercise(root, base, batches._snapshot(root), {}, supplement=supplement)
        require(old != built, "New evidence did not reach the guide.")
        auto.preflight(root, base, policy)

        def verify():
            path = directory(root) / f"evidence-{name}.json"
            require(inputs["draft"] == proposals._sha256(proposals._read_local(path))
                    and inputs["glossary"] == snapshot(root, target)
                    and inputs["catalog"] == proposals._data_digest(batches._snapshot(root)),
                    "Inputs changed after evidence review.")
            review_hash, _ = approved(root, packet["packet_sha256"], packet["records"])
            require(proposals._sha256(encode([packet["packet_sha256"], review_hash])) == digest,
                    "Review changed before publication.")
            auto.active(root, policy)
            permit(root, policy)
            auto.confirm_grant(root, policy)

        with proposals._locked(directory(root), ".evidence.lock"), proposals._locked(root / "data"):
            verify()
            target.parent.mkdir(exist_ok=True)
            batches._check_path(target.parent, directory=True)
            require(not target.exists(), "Cannot overwrite evidence.")
            proposals._write_new(proposals._staged(guide), built)
            try:
                proposals._write_new(target, output)
                try:
                    verify()
                    require(guide.read_bytes() == old, "Guide changed during validation.")
                    proposals._replace(guide)
                except BaseException:
                    if target.read_bytes() == output:
                        target.unlink()
                    raise
            finally:
                proposals._staged(guide).unlink(missing_ok=True)
            expected = {inputs["target"]: output, auto.GUIDE: built}
            return auto.ship(root, base, ref, destination, digest, expected, verify)


def main(argv=None, root=ROOT):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    commands = parser.add_subparsers(dest="command", required=True)
    for command in ("enable", "status", "disable", "check", "preview", "review", "publish"):
        sub = commands.add_parser(command, allow_abbrev=False)
        if command in ("check", "preview", "review", "publish"):
            sub.add_argument("name")
        if command == "review":
            sub.add_argument("--expect", type=proposals._digest, required=True)
            sub.add_argument("--verdict", choices=["approve", "reject"], required=True)
            sub.add_argument("--note", required=True)
        if command == "publish":
            sub.add_argument("--verified-batch", type=proposals._digest, required=True)
    a = parser.parse_args(argv)
    try:
        if a.command in ("check", "preview"):
            print(json.dumps(preview(root, a.name, require_review=a.command == "preview"), indent=2))
        elif a.command == "review":
            review(root, a.name, a.expect, a.verdict, a.note)
            print("Recorded", a.verdict, a.expect)
        elif a.command == "publish":
            print("Published", publish(root, a.name, a.verified_batch))
        else:
            path = auto.config(root).with_name(GRANT)
            if a.command == "disable":
                path.unlink(missing_ok=True)
            elif a.command == "enable":
                auto.git(root, "check-ignore", "-q", "--", ".local/" + GRANT)
                proposals._write_new(path, encode(auto.active(root)))
            if path.exists():
                permit(root, auto.active(root))
                print("Glossary publication enabled.")
            else:
                print("Glossary publication disabled.")
    except gamedev.DataError:
        parser.exit(1, "Evidence validation failed. Check local schema, links, dates, duplicates and locks.\n")
    except (OSError, ValueError, subprocess.SubprocessError):
        parser.exit(1, "Evidence workflow stopped. Check grants, verdicts, locks and Git state before retrying.\n")


if __name__ == "__main__":
    main()
