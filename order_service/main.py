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
from pydantic import BaseModel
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
from order_service.payment_client import (
    PaymentSettings,
    payment_is_ready,
    request_payment,
)
from storage.database import Database, Settings, database_error
from storage.models import Order, OrderKey

logger = logging.getLogger("uvicorn.error.order")


class OrderResult(BaseModel):
    order_id: UUID
    status: Literal["confirmed", "declined"]
    payment: PaymentResult


def replay_order(order: Order, response: Response) -> OrderResult:
    """Return the stored outcome without making another payment request."""
    confirmed = order.status == "confirmed"
    response.status_code = 200 if confirmed else 402
    payment = PaymentResult(
        order_id=order.order_id,
        payment_id=order.payment_id,
        amount_paise=order.amount_paise,
        status="paid" if confirmed else "declined",
    )
    return OrderResult(order_id=order.order_id, status=order.status, payment=payment)


async def settle_order(app: FastAPI, order: Order, response: Response) -> OrderResult:
    """Both checkout and reconciliation use the original order ID at Payment."""
    if order.status == "conflict":
        raise HTTPException(409, "Payment details conflict.")
    if order.status in ("confirmed", "declined"):
        return replay_order(order, response)

    payment_request = CheckoutRequest(
        order_id=order.order_id,
        amount_paise=order.amount_paise,
        scenario=order.scenario,
    )
    try:
        status_code, payment = await request_payment(
            app.state.payment_client, payment_request
        )
    except HTTPException as exc:
        # A timeout can arrive after Payment has already committed.
        failure_status = "conflict" if exc.status_code == 409 else "uncertain"
        await run_in_threadpool(
            store.finish, app.state.db, order.order_id, failure_status
        )
        await run_in_threadpool(app.state.cache.invalidate)
        logger.warning(
            "Order unresolved order_id=%s http_status=%s",
            order.order_id,
            exc.status_code,
        )
        raise

    order_status = "confirmed" if payment.status == "paid" else "declined"
    saved_order = await run_in_threadpool(
        store.finish, app.state.db, order.order_id, order_status, payment
    )
    await run_in_threadpool(app.state.cache.invalidate)

    # Another request may have settled the order while we waited for Payment.
    if (
        saved_order.status != order_status
        or saved_order.payment_id != payment.payment_id
    ):
        raise HTTPException(409, "Conflicting payment result.")
    logger.info("Order order_id=%s status=%s", order.order_id, order_status)
    response.status_code = status_code
    return OrderResult(order_id=order.order_id, status=order_status, payment=payment)


def create_app(transport: httpx.AsyncBaseTransport | None = None) -> FastAPI:
    @asynccontextmanager
    async def lifespan(app: FastAPI):
        settings = Settings()
        payment_settings = PaymentSettings()
        app.state.cache = CountsCache(settings)
        app.state.db = Database(settings, "order")
        try:
            async with httpx.AsyncClient(
                base_url=str(payment_settings.service_url),
                timeout=payment_settings.timeout_seconds,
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
        if not await payment_is_ready(app.state.payment_client):
            raise HTTPException(503, "Payment not ready.")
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

    order_responses = {
        200: {"model": OrderResult},
        402: {"model": OrderResult},
        409: {"model": ErrorResponse, "description": "Order ID or key conflict"},
        422: {"model": ErrorResponse, "description": "Invalid request"},
        502: {"model": ErrorResponse, "description": "Invalid payment response"},
        503: {"model": ErrorResponse, "description": "Dependency unavailable"},
        504: {"model": ErrorResponse, "description": "Payment timeout"},
    }

    @app.post("/orders", status_code=201, responses=order_responses)
    async def create_order(
        order: CheckoutRequest,
        response: Response,
        idempotency_key: IdempotencyKey = None,
    ) -> OrderResult:
        key = order.bind_key(idempotency_key, "order")
        reserved_order = await run_in_threadpool(
            store.reserve, app.state.db, order, key
        )
        if reserved_order.status == "pending":
            await run_in_threadpool(app.state.cache.invalidate)
        return await settle_order(app, reserved_order, response)

    @app.get("/orders/{order_id}")
    def order_status(order_id: UUID):
        order = store.read_order(app.state.db, order_id)
        return {
            "order_id": order.order_id,
            "status": order.status,
            "payment_id": order.payment_id,
        }

    @app.post(
        "/orders/{order_id}/reconcile", status_code=201, responses=order_responses
    )
    async def reconcile(order_id: UUID, response: Response) -> OrderResult:
        order = await run_in_threadpool(store.read_order, app.state.db, order_id)
        return await settle_order(app, order, response)

    return app


app = create_app()
