"""Order API and the local checkout page."""

import logging
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Literal
from uuid import UUID

import httpx
from fastapi import FastAPI, HTTPException, Response
from fastapi.concurrency import run_in_threadpool
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field, HttpUrl, ValidationError
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy.exc import SQLAlchemyError

from checkout import (
    VERSION,
    CheckoutRequest,
    ErrorResponse,
    Health,
    IdempotencyKey,
    PaymentResult,
    invalid_request,
)
from order_service import store
from order_service.cache import CountsCache
from storage.database import Database, Settings, database_error
from storage.models import Order, OrderKey

logger = logging.getLogger("uvicorn.error.order")


class PaymentSettings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env", extra="ignore", env_prefix="PAYMENT_"
    )
    service_url: HttpUrl = "http://127.0.0.1:8101"
    timeout_seconds: float = Field(default=3, gt=0, le=30)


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


def result_for(order: Order) -> OrderResult:
    payment = PaymentResult(
        order_id=order.order_id,
        payment_id=order.payment_id,
        amount_paise=order.amount_paise,
        status="paid" if order.status == "confirmed" else "declined",
    )
    return OrderResult(order_id=order.order_id, status=order.status, payment=payment)


async def settle(app: FastAPI, order: Order, response: Response) -> OrderResult:
    """Resume an incomplete order by replaying the same payment identity."""
    if order.status == "conflict":
        raise HTTPException(409, "Payment details conflict.")
    if order.status in ("confirmed", "declined"):
        response.status_code = 200 if order.status == "confirmed" else 402
        return result_for(order)

    request = CheckoutRequest(
        order_id=order.order_id,
        amount_paise=order.amount_paise,
        scenario=order.scenario,
    )
    try:
        code, payment = await request_payment(app.state.payment_client, request)
    except HTTPException as exc:
        status = "conflict" if exc.status_code == 409 else "uncertain"
        await run_in_threadpool(store.finish, app.state.db, order.order_id, status)
        await run_in_threadpool(app.state.cache.invalidate)
        logger.warning(
            "Order unresolved order_id=%s http_status=%s",
            order.order_id,
            exc.status_code,
        )
        raise

    status = "confirmed" if payment.status == "paid" else "declined"
    saved = await run_in_threadpool(
        store.finish, app.state.db, order.order_id, status, payment
    )
    await run_in_threadpool(app.state.cache.invalidate)
    if saved.status != status or saved.payment_id != payment.payment_id:
        raise HTTPException(409, "Conflicting payment result.")
    logger.info("Order order_id=%s status=%s", saved.order_id, status)
    response.status_code = code
    return result_for(saved)


def create_app(transport: httpx.AsyncBaseTransport | None = None) -> FastAPI:
    @asynccontextmanager
    async def lifespan(app: FastAPI):
        settings = Settings()
        downstream = PaymentSettings()
        app.state.cache = CountsCache(settings)
        app.state.db = Database(settings, "order")
        try:
            async with httpx.AsyncClient(
                base_url=str(downstream.service_url),
                timeout=downstream.timeout_seconds,
                transport=transport,
                trust_env=False,
            ) as client:
                app.state.payment_client = client
                yield
        finally:
            app.state.cache.client.close()
            app.state.db.close()

    app = FastAPI(title="ResolveAI-X Order", version=VERSION, lifespan=lifespan)
    app.add_exception_handler(RequestValidationError, invalid_request)
    app.add_exception_handler(SQLAlchemyError, database_error)

    @app.get("/", include_in_schema=False)
    async def checkout() -> FileResponse:
        return FileResponse(Path(__file__).with_name("checkout.html"))

    @app.get("/health")
    async def health() -> Health:
        return Health(service="order")

    @app.get("/ready")
    async def ready():
        if not await run_in_threadpool(app.state.db.ready, Order, OrderKey):
            raise HTTPException(503, "Order database unavailable.")
        try:
            reply = await app.state.payment_client.get("/ready")
            if reply.status_code != 200 or reply.json().get("status") != "ready":
                raise HTTPException(503, "Payment not ready.")
        except (httpx.RequestError, ValueError, AttributeError) as exc:
            raise HTTPException(503, "Payment not ready.") from exc
        redis_ok = await run_in_threadpool(app.state.cache.available)
        return {
            "status": "ready",
            "database": "ok",
            "payment": "ok",
            "redis": "ok" if redis_ok else "degraded",
        }

    @app.get("/operations/order-counts")
    def counts(response: Response) -> dict[str, int]:
        values, source = app.state.cache.counts(app.state.db)
        response.headers["X-Cache"] = source
        return values

    responses = {
        200: {"model": OrderResult},
        402: {"model": OrderResult},
        409: {"model": ErrorResponse, "description": "Order ID or key conflict"},
        422: {"model": ErrorResponse, "description": "Invalid request"},
        502: {"model": ErrorResponse, "description": "Invalid payment response"},
        503: {"model": ErrorResponse, "description": "Dependency unavailable"},
        504: {"model": ErrorResponse, "description": "Payment timeout"},
    }

    @app.post("/orders", status_code=201, responses=responses)
    async def create_order(
        order: CheckoutRequest,
        response: Response,
        idempotency_key: IdempotencyKey = None,
    ) -> OrderResult:
        key = order.bind_key(idempotency_key, "order")
        saved = await run_in_threadpool(store.reserve, app.state.db, order, key)
        if saved.status == "pending":
            await run_in_threadpool(app.state.cache.invalidate)
        return await settle(app, saved, response)

    @app.get("/orders/{order_id}")
    def order_status(order_id: UUID):
        order = store.read_order(app.state.db, order_id)
        return {
            "order_id": order.order_id,
            "status": order.status,
            "payment_id": order.payment_id,
        }

    @app.post("/orders/{order_id}/reconcile", status_code=201, responses=responses)
    async def reconcile(order_id: UUID, response: Response) -> OrderResult:
        order = await run_in_threadpool(store.read_order, app.state.db, order_id)
        return await settle(app, order, response)

    return app


app = create_app()
