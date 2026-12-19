"""Opt-in publication of independently verified, additive game catalog batches.

Only the maintainer enables a checkout. The scheduled coordinator supplies a fresh
reviewer's digest. See docs/batches.md for trust assumptions and recovery.
"""
import argparse
import io
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import uuid
import zipfile
from urllib.parse import urlsplit

import batches
import gamedev
import proposals

ROOT = Path(__file__).resolve().parent
POLICY = "catalog-publication.json"
GUIDE = "web/catalog.js"


def require(condition, message):
    if not condition:
        raise ValueError(message)


def git(root, *args, index=None):
    env = {**os.environ, "GIT_TERMINAL_PROMPT": "0"}
    if index is not None:
        env["GIT_INDEX_FILE"] = str(index)
    try:
        result = subprocess.run(["git", *args], cwd=root, capture_output=True, timeout=120, env=env)
    except subprocess.TimeoutExpired:
        raise ValueError(f"git {args[0]} timed out. Inspect local and remote state.") from None
    if result.returncode:
        raise ValueError(f"git {args[0]} failed. Inspect local and remote state before retrying.")
    return result.stdout


def identity(root):
    require(Path(git(root, "rev-parse", "--show-toplevel").decode().strip()).resolve() == root,
            "Run only from a trusted repository root.")
    branch = git(root, "branch", "--show-current").decode().strip()
    require(bool(re.fullmatch("[a-zA-Z0-9][a-zA-Z0-9._/-]*", branch)), "Expected a checked-out branch.")
    url = git(root, "remote", "get-url", "--push", "--all", "origin").strip()
    require(url and b"\n" not in url and url == git(root, "remote", "get-url", "--all", "origin").strip(),
            "Expected one origin with identical fetch and push destinations.")
    return dict(version=1, branch=branch, checkout=proposals._sha256(str(root).encode()),
                origin=proposals._sha256(url))


def config(root):
    path = root / ".local" / POLICY
    if path.parent.exists():
        batches._check_path(path.parent, directory=True)
    require(not git(root, "ls-files", "--", ".local"), "Private state must never be tracked.")
    git(root, "check-ignore", "-q", "--", ".local/" + POLICY)
    return path


def enable(root):
    policy = {**identity(root), "grant": uuid.uuid4().hex}
    path = config(root)
    path.parent.mkdir(exist_ok=True)
    proposals._write_new(path, proposals._dump(policy, b""))
    return policy


def active(root, expected=None):
    path = config(root)
    require(path.exists(), "Standing approval is disabled in this checkout.")
    policy = proposals._parse(proposals._read_local(path), POLICY)
    grant = policy.get("grant")
    require(isinstance(grant, str) and re.fullmatch("[0-9a-f]{32}", grant)
            and policy == {**identity(root), "grant": grant},
            "Checkout, branch or origin changed. Standing approval does not apply.")
    require(expected is None or policy == expected, "Standing approval changed during publication.")
    confirm_grant(root, policy)
    return policy


def confirm_grant(root, policy):
    path = root / ".local" / POLICY
    require(path.exists() and proposals._parse(proposals._read_local(path), POLICY) == policy,
            "Standing approval disabled or changed.")


def check_operation(root):
    gitdir = Path(git(root, "rev-parse", "--absolute-git-dir").decode().strip())
    blockers = ("MERGE_HEAD", "REVERT_HEAD", "CHERRY_PICK_HEAD", "rebase-merge", "rebase-apply",
                "sequencer", "BISECT_LOG", "index.lock")
    require(not any((gitdir / name).exists() for name in blockers), "Unfinished Git operation.")


def preflight(root, base, policy):
    active(root, policy)
    check_operation(root)
    ref = "refs/heads/" + policy["branch"]
    require(not git(root, "status", "--porcelain", "--untracked-files=normal"),
            "Working tree or index is not clean.")
    require(not git(root, "ls-files", "--", ".github/workflows"),
            "Check deployment workflows before publishing manually.")
    require(git(root, "rev-parse", "HEAD").decode().strip() == base, "Unexpected local revision.")
    remote = git(root, "ls-remote", "--exit-code", "origin", ref).decode().split()
    require(remote == [base, ref], "Remote branch differs. No automatic reconciliation.")
    return ref


def validate_evidence(report):
    """Only additive game examples with observation-level references qualify."""
    manifest = report["manifest"]
    counts = manifest["counts"]
    require(0 < counts["games"] <= 30 and counts["terms"] + counts["extend"] <= 45,
            "Standing approval covers up to 30 games and 45 affected terms per batch.")
    for draft in manifest["drafts"]:
        require(draft["games"], "Automatic publication needs a new game observation per draft.")
        require(all(set(update) == {"examples"} for update in draft["extend"].values()),
                "Changes to existing wording require a separate decision.")


def prepare(root, digest):
    before = batches._snapshot(root)
    sha = proposals._data_digest(before)
    selected, skipped = batches._select(root, set(), sha)
    report, changes = batches._prepare(before, selected, sha, skipped)
    require(selected and report["sha256"] == digest, "Reviewer digest does not match the current eligible batch.")
    validate_evidence(report)
    terms = {term["id"]: term for term in proposals._load_files(before)[0]}
    for name, (raw, _, _) in selected.items():
        draft = proposals._parse(raw, name)
        games = draft["games"]
        evidence = draft["evidence"]
        supported = {}
        for item in evidence:
            link = urlsplit(item["url"])
            require(link.scheme == "https" and link.hostname and "." in link.hostname
                    and link.netloc.lower() == link.hostname and not link.query and not link.fragment
                    and re.fullmatch(r"[a-z0-9.-]+", link.hostname)
                    and not link.hostname.endswith((".local", ".localhost", ".internal"))
                    and not link.hostname.rsplit(".", 1)[-1].isdigit(),
                    f"{name}: expected a public HTTPS source.")
        for key, game in games.items():
            claims = [item["supports"] for item in evidence if item["url"] == game["url"]]
            matching = [c for c in claims if game["observation"] in c and game["title"] in c]
            require(matching,
                    f"{name}: include the exact title and observation in evidence for {key}.")
            supported[key] = set().union(*(gamedev._runs(c) for c in matching))
        records = [(term, term) for term in draft["terms"]]
        records.extend((terms[key], item) for key, item in draft.get("extend", {}).items())
        for term, item in records:
            require(item["examples"] and set(item["examples"]) <= games.keys(),
                    f"{name}: every added example needs a source in this draft.")
            names = set(map(gamedev._joined, gamedev._names(term)))
            require(all(names & supported[key] for key in item["examples"]),
                    f"{name}: name each illustrated term alongside its observation.")
    require(all(k in before and (k in ("games.json", "graph.json") or
                re.fullmatch(r"terms/[a-z0-9-]+\.json", k)) for k in changes),
            "Unexpected catalog output file.")
    return before, changes, selected


def exercise(root, base, before, changes, *, supplement=None):
    """Use only tracked code and a temporary candidate catalog. No drafts or personal files."""
    with tempfile.TemporaryDirectory() as temp:
        copy = Path(temp).resolve()
        with zipfile.ZipFile(io.BytesIO(git(root, "archive", "--format=zip", base))) as archive:
            archive.extractall(copy)
        tracked = batches._snapshot(copy)
        require(before.keys() == tracked.keys() and all(
            raw.replace(b"\r\n", b"\n") == tracked[key].replace(b"\r\n", b"\n")
            for key, raw in before.items()), "Local catalog differs from the committed files.")
        for path, raw in changes.items():
            (copy / "data" / path).write_bytes(raw)
        if supplement:
            supplement(copy)
        for args in (("gamedev.py", "check"), ("vocabulary.py", "check"),
                     ("build_guide.py",), ("build_guide.py", "--check"),
                     ("-m", "unittest", "discover", "-s", "tests")):
            env = {k: v for k, v in os.environ.items() if k.upper() not in ("PYTHONHOME", "PYTHONPATH")}
            subprocess.run([sys.executable, "-B", *args], cwd=copy, env=env, check=True, timeout=600)
        return (copy / GUIDE).read_bytes()


def destination_for(root, policy):
    destination = git(root, "remote", "get-url", "--push", "--all", "origin").strip()
    require(proposals._sha256(destination) == policy["origin"] and not destination.startswith(b"-"),
            "Push destination changed.")
    return destination.decode()


def publish(root, digest):
    base = git(root, "rev-parse", "HEAD").decode().strip()
    policy = active(root)
    destination = destination_for(root, policy)
    ref = preflight(root, base, policy)
    with proposals._locked(root / ".local", "catalog-publication.lock"):
        before, changes, selected = prepare(root, digest)
        guide = root / GUIDE
        batches._check_path(guide.parent, directory=True)
        batches._check_path(guide)
        old = guide.read_bytes()
        built = exercise(root, base, before, changes)
        require(built != old, "The guide did not reflect the new records.")
        expected = {"data/" + k: v for k, v in changes.items()}
        expected[GUIDE] = built
        preflight(root, base, policy)
        with proposals._locked(root / batches.QUEUE, ".reviews.lock"), proposals._locked(root / "data"):
            return commit_and_push(root, policy, base, ref, destination, digest, before, changes, selected,
                                   guide, old, built, expected)


def commit_and_push(root, policy, base, ref, destination, digest, before, changes, selected,
                    guide, old, built, expected):
    def verify():
        require(batches._select(root, set(), proposals._data_digest(before))[0] == selected,
                "Batch membership or reviews changed. Publication stopped.")
        active(root, policy)

    verify()
    require(batches._snapshot(root) == before, "Catalog changed during testing.")
    proposals._write_new(proposals._staged(guide), built)
    try:
        proposals._commit(root / "data", before, changes)
        try:
            verify()
            require(guide.read_bytes() == old, "Guide changed during publication.")
            proposals._replace(guide)
        except BaseException:
            proposals._restore(root / "data", before, changes, list(changes))
            raise
    finally:
        proposals._staged(guide).unlink(missing_ok=True)

    return ship(root, base, ref, destination, digest, expected, verify)


def ship(root, base, ref, destination, digest, expected, verify):
    """Publish only the tested tree, including any newly created evidence file."""
    # Leave any concurrent changes untouched. Never reset, stash or force a push.
    require(all((root / p).read_bytes() == b for p, b in expected.items()),
            "Output changed. Inspect the local files.")
    paths = set(git(root, "diff", "--name-only", "-z").decode().split("\0")[:-1])
    paths.update(git(root, "ls-files", "--others", "--exclude-standard", "-z").decode().split("\0")[:-1])
    require(paths == set(expected) and not git(root, "diff", "--cached", "--name-only"),
            "Unexpected pending changes. Inspect the local files.")
    git(root, "diff", "--check")
    verify()
    # Stage directly in a private index. A concurrent staged edit must survive.
    with tempfile.TemporaryDirectory() as temp:
        index = Path(temp) / "index"
        git(root, "read-tree", base, index=index)
        git(root, "add", "--", *expected, index=index)
        tree = git(root, "write-tree", index=index).decode().strip()
        staged = git(root, "diff", "--name-only", "-z", base, tree).decode().rstrip("\0").split("\0")
        require(set(staged) == set(expected), "Unexpected staged paths. Commit stopped.")
        for path, raw in expected.items():
            require(git(root, "show", tree + ":" + path).replace(b"\r\n", b"\n")
                    == raw.replace(b"\r\n", b"\n"), "Staged bytes differ from the tested batch.")
        verify()
        check_operation(root)
        require(git(root, "rev-parse", "HEAD").decode().strip() == base, "Local branch advanced.")
        git(root, "commit", "-m", "Publish verified game catalog additions",
            "-m", "Reviewed batch " + digest, index=index)
    commit = git(root, "rev-parse", "HEAD").decode().strip()
    print(f"Local commit {commit}. Checking the outgoing revision before push.")
    require(git(root, "rev-list", "--parents", "-1", commit).decode().split() == [commit, base],
            "Unexpected outgoing history.")
    require(git(root, "rev-parse", commit + "^{tree}").decode().strip() == tree,
            "Unexpected commit contents. Push stopped.")
    # Only advance unchanged entries of the shared index. A conflict stops the push.
    git(root, "read-tree", "-m", "-i", base, commit)
    require(git(root, "ls-remote", "--exit-code", destination, ref).decode().split() == [base, ref],
            "Remote changed during publication. Push stopped.")
    require(not git(root, "status", "--porcelain") and
            git(root, "rev-parse", "HEAD").decode().strip() == commit, "Checkout changed before push.")
    check_operation(root)
    verify()
    git(root, "push", "--no-follow-tags", destination, commit + ":" + ref)
    require(git(root, "ls-remote", "--exit-code", destination, ref).decode().split() == [commit, ref],
            "Could not confirm the published revision.")
    return commit


def main(argv=None, root=ROOT):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    commands = parser.add_subparsers(dest="command", required=True)
    for command in ("enable", "disable", "status"):
        commands.add_parser(command)
    run = commands.add_parser("run", allow_abbrev=False)
    run.add_argument("--verified-batch", required=True, type=proposals._digest)
    args = parser.parse_args(argv)
    try:
        if args.command == "disable":
            config(root).unlink(missing_ok=True)
            print("Standing approval disabled.")
        elif args.command == "run":
            print("Published", publish(root, args.verified_batch))
        elif args.command == "status" and not (root / ".local" / POLICY).exists():
            print("Standing approval disabled.")
        else:
            policy = enable(root) if args.command == "enable" else active(root)
            print("Standing approval enabled for verified game additions on origin/" + policy["branch"])
    except (OSError, ValueError, gamedev.DataError, subprocess.SubprocessError):
        parser.exit(1, "Publication stopped. Check grants, preview, locks and Git state before retrying.\n")


if __name__ == "__main__":
    main()
