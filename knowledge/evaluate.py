"""Small reproducible document-level retrieval benchmark."""

import json
import statistics
from pathlib import Path
from time import perf_counter

from knowledge.search import search


def metrics(expected: set[str], retrieved: list[str], k: int):
    hits = [i for i, item in enumerate(retrieved[:k], 1) if item in expected]
    return len(hits) / k, len(hits) / len(expected), 1 / hits[0] if hits else 0


def evaluate(db, encoder, k=3):
    cases = json.loads(
        Path(__file__).with_name("queries.json").read_text(encoding="utf-8")
    )
    report = {}
    for mode in ("semantic", "hybrid"):
        scores = []
        elapsed = []
        abstained = 0
        negatives = 0
        rankings = []
        search(db, encoder, "health check", mode, k)
        for case in cases:
            expected = set(case["relevant"])
            start = perf_counter()
            found = search(db, encoder, case["query"], mode, k)
            elapsed.append(1000 * (perf_counter() - start))
            ids = [item["incident"] for item in found]
            rankings.append(ids)
            if expected:
                scores.append(metrics(expected, ids, k))
            else:
                negatives += 1
                abstained += int(not found)
        precision, recall, mrr = map(statistics.mean, zip(*scores, strict=True))
        report[mode] = {
            "k": k,
            "positives": len(scores),
            "negatives": negatives,
            "precision": round(precision, 4),
            "recall": round(recall, 4),
            "mrr": round(mrr, 4),
            "correct_abstentions": abstained,
            "mean_ms": round(statistics.mean(elapsed), 2),
            "median_ms": round(statistics.median(elapsed), 2),
            "rankings": rankings,
        }
    return report
