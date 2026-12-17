#!/usr/bin/env python3
"""Find terms and games by meaning, using a small embedding model on this computer.

Optional: gamedev.py works without it. Install requirements-agent.txt first.

    python semantic.py prepare
    python semantic.py search "the hit should land like a truck"

"prepare" is the only command that uses the network. It downloads the model into
.local/models. Searching reads that copy only, so a query never leaves the computer.

Exit codes: 0 success, 1 missing package, model or data problem, 2 bad usage.
"""

import argparse
import json
import math
import sys
import threading
from operator import mul
from pathlib import Path

import gamedev

MODEL = "sentence-transformers/all-MiniLM-L6-v2"
MODEL_DIR = Path(__file__).resolve().parent / ".local" / "models"
MAX_QUERY = 500  # Characters. The model ignores text beyond about 256 word pieces.
MAX_LIMIT = 20
MIN_SCORE = 0.3  # Cosine similarity below this is usually an unrelated topic.


class SemanticUnavailable(Exception):
    """The package or the model is missing. The message says how to fix it."""


def import_fastembed():
    """Return fastembed's model class. Imported on demand, as it is optional and slow."""
    try:
        from fastembed import TextEmbedding
    except ImportError as error:
        raise SemanticUnavailable(
            f"Semantic search needs the fastembed package ({error}). "
            "Run: python -m pip install -r requirements-agent.txt"
        ) from error
    return TextEmbedding


def load_model(download=False):
    """Return a function that turns texts into vectors. Offline unless download is set."""
    model_class = import_fastembed()
    try:
        model = model_class(MODEL, cache_dir=str(MODEL_DIR), local_files_only=not download)
    except Exception as error:  # fastembed, the model hub and onnxruntime raise many types.
        if download:
            raise SemanticUnavailable(
                f"Could not download {MODEL} to {MODEL_DIR}: {error}"
            ) from error
        raise SemanticUnavailable(
            f"The model {MODEL} could not be loaded from {MODEL_DIR}. "
            "Download it once with: python semantic.py prepare"
        ) from error
    return model.embed


def _unit(vector):
    values = [float(value) for value in vector]
    length = math.sqrt(sum(value * value for value in values)) or 1.0
    return [value / length for value in values]


def _term_passages(term):
    """Short texts, embedded separately so one matching phrase is not diluted by the rest."""
    names = ", ".join([term["term"], *term["aliases"]])
    return [names, f"{term['term']}: {term['definition']}", *term["phrases"]]


def _game_passages(game):
    names = ", ".join([game["title"], *game.get("aliases", [])])
    return [names, f"{game['title']}: {game['observation']}"]


class SemanticIndex:
    """Passage vectors kept in memory and matched to the catalog on every search.

    Vectors are keyed by the text itself. A changed record is embedded again, an unchanged
    one is reused and a removed one is dropped, so results cannot come from an old catalog.
    """

    def __init__(self, load_embedder=load_model):
        self._load_embedder = load_embedder
        self._embed = None
        self._vectors = {}
        self._lock = threading.Lock()

    def _refresh(self, texts):
        if self._embed is None:
            # A failure is not remembered, so "prepare" works without a restart.
            self._embed = self._load_embedder()
        kept = {text: self._vectors[text] for text in texts if text in self._vectors}
        new = [text for text in dict.fromkeys(texts) if text not in kept]
        if new:
            kept.update(zip(new, map(_unit, self._embed(new)), strict=True))
        self._vectors = kept

    def search(self, query, terms, games, limit=5):
        """Return (terms, games), each up to `limit` (score, matched text, record or id)."""
        term_texts = [(term, _term_passages(term)) for term in terms]
        game_texts = [(key, _game_passages(game)) for key, game in games.items()]
        with self._lock:
            self._refresh([text for _, texts in term_texts + game_texts for text in texts])
            vectors = self._vectors
            [wanted] = map(_unit, self._embed([query]))

        def rank(records):
            ranked = []
            for record, texts in records:
                score, text = max(
                    (sum(map(mul, wanted, vectors[text])), text) for text in texts
                )
                if score >= MIN_SCORE:
                    ranked.append((round(score, 3), text, record))
            ranked.sort(key=lambda item: -item[0])  # Stable, so ties keep catalog order.
            return ranked[:limit]

        return rank(term_texts), rank(game_texts)


def compact(term, games):
    """A term with its game examples written out, and its long plan reduced to a flag."""
    record = gamedev._expand(None, term, games)
    del record["score"]
    record["has_plan"] = record.pop("plan", None) is not None
    return record


def search_result(index, query, terms, games, limit=5):
    """The JSON answer shared by this command and the MCP tool."""
    found_terms, found_games = index.search(query, terms, games, limit)
    return {
        "query": query,
        "model": MODEL,
        "results": [
            {"score": score, "matched": text, **compact(term, games)}
            for score, text, term in found_terms
        ],
        "games": [
            {
                "score": score,
                "matched": text,
                "id": key,
                **games[key],
                "terms": [term["id"] for term in terms if key in term["examples"]],
            }
            for score, text, key in found_games
        ],
    }


def prepare():
    load_model(download=True)
    # Load again offline, so success means that searching will work without a network.
    [vector] = load_model()(["ready"])
    print(f"Ready: {MODEL} in {MODEL_DIR} ({len(vector)} dimensions).")


def _query(text):
    if len(text) > MAX_QUERY:
        raise argparse.ArgumentTypeError(f"must be {MAX_QUERY} characters or fewer")
    return gamedev._query(text)


def _limit(text):
    value = gamedev._whole_number(1)(text)
    if value > MAX_LIMIT:
        raise argparse.ArgumentTypeError(f"must be {MAX_LIMIT} or less")
    return value


def main(argv=None, data_dir=gamedev.DATA_DIR, index=None):
    parser = argparse.ArgumentParser(
        prog="semantic.py", description="Find terms and games by meaning, offline."
    )
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("prepare", help="download the model once (uses the network)")
    find = commands.add_parser("search", help="print the closest terms and games as JSON")
    find.add_argument("query", type=_query, help="description of the wanted behavior")
    find.add_argument("--limit", type=_limit, default=5, help="default: 5")
    args = parser.parse_args(argv)
    try:
        if args.command == "prepare":
            prepare()
        else:
            terms, games = gamedev.load(Path(data_dir))
            result = search_result(index or SemanticIndex(), args.query, terms, games, args.limit)
            gamedev._print_json(result)
    except gamedev.DataError as error:
        print(f"error: {error.problems[0]}", file=sys.stderr)
        print("Fix the data, then run: python gamedev.py check", file=sys.stderr)
        return 1
    except SemanticUnavailable as error:
        print(f"error: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    # Piped output on Windows otherwise uses a legacy code page and can crash.
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8")
    sys.exit(main())
