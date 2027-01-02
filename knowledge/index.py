"""PostgreSQL index with immutable revisions and atomic publication."""

import os

import psycopg
from pgvector.psycopg import register_vector

from knowledge.documents import Runbook, chunks
from knowledge.prepare import CACHE, REVISION

SCHEMA = """
CREATE EXTENSION IF NOT EXISTS vector;
CREATE TABLE IF NOT EXISTS runbooks (
    incident text NOT NULL,
    version integer NOT NULL CHECK (version>0),
    title text NOT NULL,
    service text NOT NULL,
    digest text NOT NULL,
    encoder text NOT NULL,
    indexed_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (incident,version)
);
CREATE TABLE IF NOT EXISTS chunks (
    incident text NOT NULL,
    version integer NOT NULL,
    position integer NOT NULL,
    heading text NOT NULL,
    body text NOT NULL,
    embedding vector(384) NOT NULL,
    keywords tsvector NOT NULL,
    PRIMARY KEY (incident,version,position),
    FOREIGN KEY (incident,version) REFERENCES runbooks
);
CREATE INDEX IF NOT EXISTS chunks_keywords ON chunks USING gin(keywords);
"""


def connect():
    return psycopg.connect(
        host="127.0.0.1",
        port=int(os.getenv("RX_KB_PORT", "55434")),
        dbname="resolveai_x_knowledge",
        user="rx_knowledge",
        password=(CACHE / "password").read_text().strip(),
        connect_timeout=6,
        autocommit=True,
        options="-c statement_timeout=15000",
    )


def initialize(db):
    db.execute(SCHEMA)
    register_vector(db)


def publish(db, book: Runbook, encoder) -> bool:
    """One writer per incident. A failed embedding leaves the last revision active."""
    with db.transaction():
        db.execute("SELECT pg_advisory_xact_lock(hashtext(%s))", (book.incident,))
        last = db.execute(
            "SELECT version,digest,encoder FROM runbooks WHERE incident=%s ORDER BY version DESC LIMIT 1",
            (book.incident,),
        ).fetchone()
        if last:
            if last == (book.version, book.digest, REVISION):
                return False
            if book.version <= last[0]:
                raise ValueError(f"Increase the document version for {book.incident}")
        db.execute(
            "INSERT INTO runbooks(incident,version,title,service,digest,encoder) VALUES(%s,%s,%s,%s,%s,%s)",
            (
                book.incident,
                book.version,
                book.title,
                book.service,
                book.digest,
                REVISION,
            ),
        )
        for position, (heading, body) in enumerate(chunks(book)):
            text = f"{book.title}. {heading}. {body}"
            embedding = encoder.encode(text)
            db.execute(
                """INSERT INTO chunks VALUES(%s,%s,%s,%s,%s,%s,
              setweight(to_tsvector('english',%s),'A') || to_tsvector('english',%s))""",
                (
                    book.incident,
                    book.version,
                    position,
                    heading,
                    body,
                    embedding,
                    book.title,
                    body,
                ),
            )
        return True
