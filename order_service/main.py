"""Order API and the local checkout page."""

import logging
import os
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Literal
from uuid import UUID

import httpx
from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field, HttpUrl, ValidationError

from checkout import (
    VERSION,
    CheckoutRequest,
    ErrorResponse,
    Health,
    PaymentResult,
    invalid_request,
)

logger = logging.getLogger("uvicorn.error.order")


class Settings(BaseModel):
    payment_url: HttpUrl
    timeout: float = Field(gt=0, le=30)


class OrderResult(BaseModel):
    order_id: UUID
    status: Literal["confirmed", "declined"]
    payment: PaymentResult


async def request_payment(
    client: httpx.AsyncClient, order: CheckoutRequest
) -> tuple[int, PaymentResult]:
    """Only accept a matching, internally consistent payment result."""
    try:
        reply = await client.post("/payments", json=order.model_dump(mode="json"))
    except httpx.TimeoutException as exc:
        raise HTTPException(504, "Payment service timed out.") from exc
    except httpx.RequestError as exc:
        raise HTTPException(503, "Payment service unavailable.") from exc

    if reply.status_code == 409:
        raise HTTPException(409, "Order ID already used with different details.")
    if reply.status_code in (502, 503, 504):
        raise HTTPException(503, "Payment service unavailable.")
    if reply.status_code not in (200, 201, 402):
        raise HTTPException(502, "Unexpected payment service status.")

    invalid = HTTPException(502, "Invalid payment service response.")
    if (
        reply.headers.get("content-type", "").split(";")[0].strip().lower()
        != "application/json"
    ):
        raise invalid
    try:
        payment = PaymentResult.model_validate_json(reply.content, strict=True)
    except ValidationError as exc:
        raise invalid from exc

    expected_status = "declined" if reply.status_code == 402 else "paid"
    if (
        payment.order_id != order.order_id
        or payment.amount_paise != order.amount_paise
        or payment.status != expected_status
        or (payment.status == "declined") != (order.scenario == "decline")
    ):
        raise invalid
    return reply.status_code, payment


def create_app(transport: httpx.AsyncBaseTransport | None = None) -> FastAPI:
    @asynccontextmanager
    async def lifespan(app: FastAPI):
        settings = Settings(
            payment_url=os.getenv("PAYMENT_SERVICE_URL", "http://127.0.0.1:8101"),
            timeout=os.getenv("PAYMENT_TIMEOUT_SECONDS", "3"),
        )
        async with httpx.AsyncClient(
            base_url=str(settings.payment_url),
            timeout=settings.timeout,
            transport=transport,
            trust_env=False,
        ) as client:
            app.state.payment_client = client
            yield

    app = FastAPI(title="ResolveAI-X Order", version=VERSION, lifespan=lifespan)
    app.add_exception_handler(RequestValidationError, invalid_request)

    @app.get("/", include_in_schema=False)
    async def checkout() -> FileResponse:
        return FileResponse(Path(__file__).with_name("checkout.html"))

    @app.get("/health")
    async def health() -> Health:
        return Health(service="order")

    @app.post(
        "/orders",
        status_code=201,
        responses={
            200: {"model": OrderResult},
            402: {"model": OrderResult},
            409: {"model": ErrorResponse, "description": "Order ID conflict"},
            422: {"model": ErrorResponse, "description": "Invalid request"},
            502: {"model": ErrorResponse, "description": "Invalid payment response"},
            503: {"model": ErrorResponse, "description": "Payment unavailable"},
            504: {"model": ErrorResponse, "description": "Payment timeout"},
        },
    )
    async def create_order(
        order: CheckoutRequest, request: Request, response: Response
    ) -> OrderResult:
        try:
            code, payment = await request_payment(
                request.app.state.payment_client, order
            )
        except HTTPException as exc:
            logger.warning(
                "Order failed order_id=%s http_status=%s",
                order.order_id,
                exc.status_code,
            )
            raise
        response.status_code = code
        status = "confirmed" if payment.status == "paid" else "declined"
        logger.info("Order order_id=%s status=%s", order.order_id, status)
        return OrderResult(order_id=order.order_id, status=status, payment=payment)

    return app


app = create_app()
