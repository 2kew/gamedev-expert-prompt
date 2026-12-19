"""Grade the frozen, independently authored player questions with live Codex."""
import argparse
import hashlib
import json
from pathlib import Path
import sys
import time

import codex_lookup
import gamedev
import vocabulary

ROOT = Path(__file__).resolve().parent
FROZEN = "475b1c871b0c6fe5ecef6d33a10acdd6590dbd591274dc08d6cfa28abfb1c0df"


def questions(path=ROOT / "research/unseen.json"):
    content = path.read_bytes().replace(b"\r\n", b"\n")
    if hashlib.sha256(content).hexdigest() != FROZEN:
        raise ValueError("The frozen player benchmark changed")
    return json.loads(content)


def grade(cases, predictions):
    if len(cases) != len(predictions) or not cases:
        raise ValueError("One prediction per question required")
    correct = sum(c["term"] == p for c, p in zip(cases, predictions))
    return dict(requests=len(cases), blind_first=correct, abstained=predictions.count(None),
                accuracy=correct / len(cases), minimum_correct=9 * len(cases) // 10 + 1,
                passed=10 * correct > 9 * len(cases))


def predict(queries, catalog, executable, batch_size):
    decisions = []
    for start in range(0, len(queries), batch_size):
        batch = queries[start:start + batch_size]
        answers = codex_lookup.lookup_batch(batch, catalog, executable=executable, limit=1)
        for answer in answers:
            hits = answer["results"]
            decisions.append(hits[0]["term"] if hits else None)
        print(f"Completed {len(decisions)} of {len(queries)}", file=sys.stderr, flush=True)
    return decisions


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--codex-executable", type=Path, required=True,
                        help="trusted Codex binary, sends public benchmark and concept data to ChatGPT")
    parser.add_argument("--batch-size", type=int, default=15,
                        help="1 for a private context per question, up to 25 for shared-context batches")
    parser.add_argument("--save", type=Path, help="write the ordered choices to a new local audit file")
    args = parser.parse_args(argv)
    if not 1 <= args.batch_size <= 25:
        parser.error("batch size must be between 1 and 25")
    try:
        if args.save and args.save.exists():
            raise ValueError("Choose a new audit file path")
        cases = questions()
        rows = vocabulary.load()
        terms, _ = gamedev.load(gamedev.DATA_DIR)
        catalog = vocabulary.semantic_catalog(rows, terms)
        start = time.monotonic()
        choices = predict([case["query"] for case in cases], catalog, args.codex_executable, args.batch_size)
        data = (json.dumps(choices, ensure_ascii=False, indent=2) + "\n").encode("utf8")
        if args.save:
            with args.save.open("xb") as stream:
                stream.write(data)
        result = grade(cases, choices)
        result.update(method="live-codex", candidates=len(catalog), benchmark_sha256=FROZEN,
                      answers_sha256=hashlib.sha256(data).hexdigest(), batch_size=args.batch_size,
                      elapsed_seconds=round(time.monotonic() - start, 2))
        print(json.dumps(result, indent=2))
        return 0 if result["passed"] else 1
    except (ValueError, OSError, codex_lookup.LookupError, gamedev.DataError) as error:
        parser.error(str(error))


if __name__ == "__main__":
    sys.exit(main())
