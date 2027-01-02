"""Rank sections, then return at most one cited passage per incident."""

import re

from psycopg.rows import dict_row

from knowledge.prepare import REVISION

# Exact cosine search is cheaper to maintain than an ANN index for this small corpus.
SQL = """
WITH latest AS (
    SELECT DISTINCT ON (incident) * FROM runbooks ORDER BY incident,version DESC
), q AS (SELECT websearch_to_tsquery('english',%(terms)s) AS terms)
SELECT incident, version, title, service, heading, body, position,
       1 - (embedding <=> %(vector)s::vector) AS similarity,
       ts_rank_cd(keywords, q.terms) AS lexical
FROM latest JOIN chunks USING (incident,version) CROSS JOIN q
WHERE encoder=%(encoder)s
  AND (%(service)s::text IS NULL OR service=%(service)s)
  AND (%(incident)s::text IS NULL OR incident=%(incident)s)
ORDER BY incident,position
"""


def search(
    db, encoder, query: str, mode="hybrid", k=3, service=None, incident=None
) -> list[dict]:
    if mode not in ("semantic", "keyword", "hybrid") or not 1 <= k <= 10:
        raise ValueError("Invalid mode or result limit")
    words = re.findall(r"[a-z0-9]+", query.lower())
    if not words:
        return []
    vector = None if mode == "keyword" else encoder.encode(query)
    with db.cursor(row_factory=dict_row) as cur:
        cur.execute(
            SQL,
            {
                "terms": " OR ".join(words),
                "vector": vector,
                "encoder": REVISION,
                "service": service,
                "incident": incident,
            },
        )
        rows = cur.fetchall()

    # Only fuse candidates that meet a relevance floor. A nearest neighbour alone
    # does not imply an answer exists in the library.
    scores = {}
    for field in ("similarity", "lexical"):
        if (field == "similarity" and mode == "keyword") or (
            field == "lexical" and mode == "semantic"
        ):
            continue
        floor = 0.35 if field == "similarity" else 0.0
        candidates = [i for i, row in enumerate(rows) if row[field] > floor]
        candidates.sort(key=lambda i: rows[i][field], reverse=True)
        for rank, i in enumerate(candidates[:20], 1):
            scores[i] = scores.get(i, 0) + 1 / (10 + rank)
    results = []
    seen = set()
    for i in sorted(scores, key=scores.get, reverse=True):
        row = rows[i]
        name = row["incident"]
        if name in seen:
            continue
        seen.add(name)
        anchor = row["heading"].lower().replace(" ", "-")
        results.append(
            {
                **row,
                "rank": len(results) + 1,
                "score": scores[i],
                "citation": f"runbooks/{name}.md#{anchor}",
            }
        )
        if len(results) == k:
            break
    return results
