"""Only emit known route templates, opaque identifiers and fixed error categories."""

import re
from datetime import UTC, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

Service = Literal["order", "payment", "control"]
IDENTIFIER = re.compile(r"[a-f0-9]{32}")
ERRORS = {
    401: "unauthorized",
    403: "forbidden",
    404: "not_found",
    409: "conflict",
    402: "declined",
    422: "invalid_input",
    502: "invalid_dependency_response",
    503: "unavailable",
    504: "timeout",
}


class RequestLog(BaseModel):
    model_config = ConfigDict(extra="ignore")
    timestamp: datetime = Field(default_factory=lambda: datetime.now(UTC))
    level: Literal["INFO", "WARNING", "ERROR"]
    service: Service
    request_id: str = Field(pattern="^[0-9a-f]{32}$")
    trace_id: str = Field(pattern="^[0-9a-f]{32}$")
    endpoint: str
    status_code: int
    duration_ms: float
    error: str | None


def error_category(status: int) -> str | None:
    if status < 400:
        return None
    return ERRORS.get(status, "server_error" if status >= 500 else "client_error")
