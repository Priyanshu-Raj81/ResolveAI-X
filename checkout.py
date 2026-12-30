"""Contracts shared by both sides of the synthetic checkout API."""

from typing import Annotated, Literal
from uuid import UUID, uuid4

from fastapi import Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field

VERSION = "0.1.0"
Paise = Annotated[int, Field(strict=True, gt=0, le=10_000_000)]


class CheckoutRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    order_id: UUID = Field(default_factory=uuid4)
    amount_paise: Paise
    scenario: Literal["approve", "decline"] = "approve"


class PaymentResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    order_id: UUID
    payment_id: UUID
    amount_paise: Paise
    status: Literal["paid", "declined"]


class Health(BaseModel):
    service: str
    version: str = VERSION
    status: Literal["ok"] = "ok"


class ErrorResponse(BaseModel):
    detail: str


async def invalid_request(
    request: Request, exc: RequestValidationError
) -> JSONResponse:
    """Avoid echoing unexpected fields or submitted values to the caller."""
    return JSONResponse(
        status_code=422,
        content={
            "detail": "Use integer amount_paise from 1 to 10000000, an optional "
            "UUID order_id and optional scenario approve or decline only."
        },
    )
