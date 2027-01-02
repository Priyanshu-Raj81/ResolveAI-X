"""Commands for maintaining and querying the local runbook library."""

import argparse
import json

import psycopg
from pgvector.psycopg import register_vector

from knowledge.documents import runbooks
from knowledge.embedding import Encoder
from knowledge.evaluate import evaluate
from knowledge.index import connect, initialize, publish
from knowledge.search import search


def main():
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="action", required=True)
    sub.add_parser("index")
    query = sub.add_parser("search")
    query.add_argument("text")
    query.add_argument(
        "--mode", choices=["keyword", "semantic", "hybrid"], default="hybrid"
    )
    query.add_argument("--service")
    query.add_argument("--incident")
    for cmd in [query, sub.add_parser("evaluate")]:
        cmd.add_argument("-k", type=int, choices=range(1, 11), default=3)
    args = parser.parse_args()
    with connect() as db:
        if args.action == "index":
            initialize(db)
            encoder = Encoder()
            books = runbooks()
            updated = sum(publish(db, book, encoder) for book in books)
            result = {"published": updated, "unchanged": len(books) - updated}
        else:
            register_vector(db)
            if args.action == "evaluate":
                result = evaluate(db, Encoder(), args.k)
            else:
                encoder = None if args.mode == "keyword" else Encoder()
                hits = search(
                    db,
                    encoder,
                    args.text,
                    args.mode,
                    args.k,
                    args.service,
                    args.incident,
                )
                result = {"status": "matched" if hits else "no_match", "results": hits}
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    try:
        main()
    except (psycopg.Error, OSError) as exc:
        raise SystemExit(
            "Check local knowledge database, model and index setup."
        ) from exc
