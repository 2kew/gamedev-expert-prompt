"""Measure local batch validation in a disposable catalog. No network or real reviews."""
import argparse
import json
import shutil
import tempfile
import time
from datetime import date
from pathlib import Path

import batches
import gamedev
import proposals


def sample(number, today):
    """Ten fictional games and forty linked mechanics, clearly separated from real evidence."""
    draft = {"summary": "Synthetic load test only.", "terms": [], "games": {}, "nodes": {}, "evidence": []}
    for i in range(number * 10, number * 10 + 10):
        game = f"fixture-game-{i}"
        url = f"https://example.invalid/{i}"
        draft["games"][game] = dict(title=f"Fixture game {i}", url=url, reviewed=today,
                                    observation="Placeholder used only for timing.")
        for j in range(i * 4, i * 4 + 4):
            key = f"fixture-effect-{j}"
            term = f"Fixture effect {j}"
            phrase = f"trigger test behavior {j}"
            draft["terms"].append(dict(id=key, term=term, phrases=[phrase], aliases=[f"variant{j}"],
                definition="Exercise a sample state change.", implementation="Queue the event.",
                tradeoff="Check timing.", reviewed=today, related=["state-machine"], examples=[game]))
            draft["nodes"][key] = dict(intent=phrase, techniques=["state"], tests=["Check the transition."],
                links=[dict(type="requires", target="state-machine", why="Owns the test event.")])
            draft["evidence"].append(dict(url=url, supports=f"{term} is synthetic."))
    return draft


def run(count):
    with tempfile.TemporaryDirectory() as folder:
        root = Path(folder).resolve()
        shutil.copytree(gamedev.DATA_DIR, root / "data")
        queue = root / batches.QUEUE
        queue.mkdir(parents=True)
        before = proposals._snapshot(root / "data")
        old = proposals._load_files(before)
        baseline = proposals._data_digest(before)
        today = date.today().isoformat()
        for i in range(count):
            raw = proposals._dump(sample(i, today), b"")
            path = queue / f"fixture-{i}.json"
            path.write_bytes(raw)
            # Fixtures exercise the publication gate, never a proxy for real human review.
            proposals._review_path(path).write_bytes(proposals._dump(dict(
                data_sha256=baseline, proposal_sha256=proposals._sha256(raw),
                verdict="approve", reviewed_at=today, note="Synthetic load test only."), b""))
        start = time.perf_counter()
        preview = batches.preview(root)
        split = time.perf_counter()
        batches.apply(root, (), preview["sha256"])
        end = time.perf_counter()
        updated = proposals._load_files(proposals._snapshot(root / "data"))
        if tuple(map(len, updated)) != (len(old[0])+40*count, len(old[1])+10*count):
            raise RuntimeError("Unexpected merged catalog size")
        queries = list(proposals._lookups(*updated))
        return dict(synthetic=True, new=preview["manifest"]["counts"], checked_lookups=len(queries),
                    preview_seconds=round(split-start, 3), apply_seconds=round(end-split, 3))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--drafts", type=int, default=100)
    args = parser.parse_args()
    if not 1 <= args.drafts <= 250:
        parser.error("Use 1 to 250 drafts.")
    print(json.dumps(run(args.drafts), indent=2))
