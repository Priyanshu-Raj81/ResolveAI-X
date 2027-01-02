"""Local incident control API. Only trusted operators can change state."""

import os
import secrets
import sqlite3
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated, Literal

from fastapi import Depends, FastAPI, Header, HTTPException, Query
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict

from checkout import VERSION, Health
from control import dependencies, store
from control.filtering import Notification
from observability.http import instrument


class Update(BaseModel):
    model_config = ConfigDict(extra="forbid")
    status: Literal["acknowledged", "resolved"]


def create_app(
    path: Path = Path("/app/state/incidents.db"), token: str | None = None
) -> FastAPI:
    @asynccontextmanager
    async def lifespan(app: FastAPI):
        secret = (
            token
            or Path(os.getenv("RX_WEBHOOK_FILE", "/run/secrets/webhook"))
            .read_text()
            .strip()
        )
        if len(secret) < 32:
            raise RuntimeError("Missing or weak control secret.")
        app.state.authorization = f"Bearer {secret}".encode()
        store.initialize(path)
        try:
            yield
        finally:
            app.state.traces.shutdown()

    app = FastAPI(title="ResolveAI-X Control", version=VERSION, lifespan=lifespan)
    instrument(app, "control")

    def authorize(authorization: str = Header(default="")):
        if not secrets.compare_digest(authorization.encode(), app.state.authorization):
            raise HTTPException(401, "Authorization required.")

    @app.exception_handler(RequestValidationError)
    async def invalid(request, exc):
        return JSONResponse({"detail": "Invalid control request."}, status_code=422)

    @app.exception_handler(sqlite3.Error)
    async def unavailable(request, exc):
        return JSONResponse({"detail": "Incident store unavailable."}, status_code=503)

    @app.get("/health")
    def health() -> Health:
        return Health(service="control")

    @app.get("/ready")
    def ready():
        with store.connect(path) as db:
            db.execute("SELECT id FROM incidents LIMIT 0")
        return {"status": "ready"}

    @app.post("/webhooks/alertmanager", dependencies=[Depends(authorize)])
    def webhook(payload: Notification):
        return {"incident_ids": store.ingest(path, payload.alerts)}

    @app.get("/incidents")
    def incidents():
        with store.connect(path) as db:
            return [
                dict(row)
                for row in db.execute(
                    "SELECT * FROM incidents ORDER BY id DESC LIMIT 100"
                )
            ]

    @app.get("/incidents/{incident_id}")
    def detail(incident_id: int):
        with store.connect(path) as db:
            result = store.incident(db, incident_id)
            events = db.execute(
                "SELECT status,recorded FROM timeline WHERE incident_id=? ORDER BY rowid",
                (incident_id,),
            )
            result["timeline"] = [dict(row) for row in events]
            return result

    @app.patch("/incidents/{incident_id}", dependencies=[Depends(authorize)])
    def update(incident_id: int, change: Update):
        return store.transition(path, incident_id, change.status)

    @app.get("/dependencies")
    def dependencies_view(
        focus: str = "order",
        trace_id: Annotated[
            str | None, Query(pattern=r"^[0-9a-f]{16}([0-9a-f]{16})?$")
        ] = None,
        incident_id: int | None = None,
    ):
        graph = dependencies.build_graph(dependencies.read_traces(trace_id))
        events = incidents() if incident_id is not None else []
        return dependencies.analyze(graph, focus, events, incident_id)

    return app


app = create_app()
