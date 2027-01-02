"""Test the real pgvector and FTS implementation within a rolled back schema."""

import os
from dataclasses import replace
from uuid import uuid4

import psycopg
import pytest
from psycopg import sql

from knowledge.documents import chunks, load, runbooks
from knowledge.embedding import Encoder
from knowledge.evaluate import metrics
from knowledge.index import connect, initialize, publish
from knowledge.search import search


@pytest.fixture(scope="module")
def encoder():
    return Encoder()


@pytest.fixture
def database():
    if os.getenv("RX_DB_NAME") == "resolveai_x_test":
        db = psycopg.connect(
            host="127.0.0.1",
            port=int(os.environ["RX_DB_PORT"]),
            dbname="resolveai_x_test",
            user="rx_admin",
            password=os.environ["RX_ADMIN_PASSWORD"],
            autocommit=True,
        )
    else:
        db = connect()
    with db, db.transaction(force_rollback=True):
        schema = sql.Identifier("test_" + uuid4().hex)
        db.execute(sql.SQL("CREATE SCHEMA {}").format(schema))
        db.execute(sql.SQL("SET LOCAL search_path TO {}, public").format(schema))
        initialize(db)
        yield db


def test_loading_and_chunking(tmp_path):
    books = runbooks()
    assert len(books) == 10
    assert all(len(list(chunks(book))) == 7 for book in books)
    doc = tmp_path / "bad.md"
    doc.write_text("# Broken")
    with pytest.raises(ValueError):
        load(doc)
    sample = replace(books[0], sections={"Symptoms": "word " * 180})
    assert [len(body.split()) for _, body in chunks(sample)] == [90, 90, 30]


def test_versioning_and_rollback(database, encoder):
    book = runbooks()[0]
    assert publish(database, book, encoder)
    assert not publish(database, book, encoder)
    with pytest.raises(ValueError):
        publish(database, replace(book, digest="changed"), encoder)
    revised = replace(
        book,
        version=2,
        digest="changed",
        sections={"Symptoms": "Synthetic new revision"},
    )
    assert publish(database, revised, encoder)
    with pytest.raises(ValueError):
        publish(database, book, encoder)
    with pytest.raises(ValueError):
        publish(
            database,
            replace(
                revised,
                version=3,
                sections={"Symptoms": "antidisestablishmentarianism " * 90},
            ),
            encoder,
        )
    assert database.execute("SELECT count(*) FROM runbooks").fetchone() == (2,)
    result = search(database, None, "synthetic", "keyword")
    assert len(result) == 1 and result[0]["version"] == 2
    assert search(database, None, "timeout", "keyword") == []


def test_retrieval_and_citations(database, encoder):
    for book in runbooks():
        publish(database, book, encoder)
    for mode in ("keyword", "semantic", "hybrid"):
        result = search(database, encoder, "Redis connection failure", mode)
        assert result[0]["incident"] == "redis-failure"
        assert result[0]["citation"].startswith("runbooks/redis-failure.md#")
        assert len({r["incident"] for r in result}) == len(result)
        assert result[0]["rank"] == 1
    assert (
        search(
            database,
            encoder,
            "Redis connection failure",
            service="payment",
            mode="keyword",
            incident="redis-failure",
        )
        == []
    )
    assert search(database, encoder, "sourdough recipes") == []
    assert search(database, encoder, "   ") == []


def test_ranking_metrics():
    assert metrics({"a", "c"}, ["b", "c", "d"], 3) == (1 / 3, 0.5, 0.5)
    assert metrics({"a"}, [], 3) == (0, 0, 0)
