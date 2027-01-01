"""A separate local incident journal survives checkout database outages."""

import sqlite3
from contextlib import closing, contextmanager
from datetime import UTC, datetime
from pathlib import Path

from fastapi import HTTPException

from control.filtering import Alert
from observability.tracing import dependency_span


@contextmanager
def connect(path: Path):
    with dependency_span("sqlite incidents"), closing(sqlite3.connect(path)) as db, db:
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys=ON")
        yield db


def initialize(path: Path):
    with connect(path) as db:
        db.executescript("""
        CREATE TABLE IF NOT EXISTS incidents(
            id INTEGER PRIMARY KEY,
            service TEXT NOT NULL, name TEXT NOT NULL, started TEXT NOT NULL,
            severity TEXT NOT NULL, metric TEXT NOT NULL, observed REAL NOT NULL,
            diagnosis TEXT NOT NULL, status TEXT NOT NULL,
            UNIQUE(service,name,started)
        );
        CREATE TABLE IF NOT EXISTS timeline(
            incident_id INTEGER NOT NULL REFERENCES incidents(id),
            status TEXT NOT NULL, recorded TEXT NOT NULL,
            PRIMARY KEY(incident_id,status)
        );
        """)


def record(db: sqlite3.Connection, incident_id: int, status: str):
    db.execute("UPDATE incidents SET status=? WHERE id=?", (status, incident_id))
    db.execute(
        "INSERT INTO timeline VALUES(?,?,?)",
        (incident_id, status, datetime.now(UTC).isoformat()),
    )


def ingest(path: Path, alerts: list[Alert]) -> list[int]:
    ids = []
    with connect(path) as db:
        db.execute("BEGIN IMMEDIATE")
        for alert in alerts:
            fields = alert.sanitized()
            inserted = db.execute(
                """
                INSERT INTO incidents(service,name,started,severity,metric,observed,diagnosis,status)
                VALUES(:service,:name,:started,:severity,:metric,:observed,:diagnosis,'open')
                ON CONFLICT(service,name,started) DO NOTHING
                """,
                fields,
            )
            row = db.execute(
                """SELECT id,status FROM incidents
                WHERE service=:service AND name=:name AND started=:started""",
                fields,
            ).fetchone()
            incident_id = row["id"]
            if inserted.rowcount:
                record(db, incident_id, "open")
            # A late duplicate must never reopen a cleared incident.
            if alert.status == "resolved" and row["status"] in ("open", "acknowledged"):
                record(db, incident_id, "recovering")
            ids.append(incident_id)
    return ids


def incident(db: sqlite3.Connection, incident_id: int) -> dict:
    row = db.execute("SELECT * FROM incidents WHERE id=?", (incident_id,)).fetchone()
    if row is None:
        raise HTTPException(404, "Incident not found.")
    return dict(row)


def transition(path: Path, incident_id: int, status: str) -> dict:
    with connect(path) as db:
        db.execute("BEGIN IMMEDIATE")
        previous = incident(db, incident_id)["status"]
        if (previous, status) not in {
            ("open", "acknowledged"),
            ("recovering", "resolved"),
        }:
            raise HTTPException(409, "Invalid incident transition.")
        record(db, incident_id, status)
        return incident(db, incident_id)
