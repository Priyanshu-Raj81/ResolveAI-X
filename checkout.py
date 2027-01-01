"""Contracts shared by both sides of the synthetic checkout API."""

from typing import Annotated, Literal
from uuid import NAMESPACE_URL, UUID, uuid4, uuid5

from fastapi import Header, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field

VERSION = "0.3.0"
IdempotencyKey = Annotated[
    str | None, Header(alias="Idempotency-Key", pattern=r"^[A-Za-z0-9._:-]{1,128}$")
]
Paise = Annotated[int, Field(strict=True, gt=0, le=10_000_000)]


class CheckoutRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    order_id: UUID = Field(default_factory=uuid4)
    amount_paise: Paise
    scenario: Literal["approve", "decline"] = "approve"

    @property
    def expected_payment_status(self) -> Literal["paid", "declined"]:
        return "paid" if self.scenario == "approve" else "declined"

    def bind_key(self, key: str | None, service: Literal["order", "payment"]) -> str:
        """Keep the caller's order ID, or derive a stable one for key-only retries."""
        if key is None:
            return str(self.order_id)
        if "order_id" not in self.model_fields_set:
            self.order_id = uuid5(NAMESPACE_URL, f"resolveai-x/{service}/{key}")
        return key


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
            "UUID order_id and optional scenario approve or decline only. "
            "Use 1-128 letters, digits, dot, colon, dash or underscore for Idempotency-Key."
        },
    )
