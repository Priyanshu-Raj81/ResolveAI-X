"""Simulate a payment inside a transaction owned by Payment."""

import logging
from contextlib import asynccontextmanager
from uuid import uuid4

from fastapi import FastAPI, HTTPException, Response
from fastapi.exceptions import RequestValidationError
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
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
from storage.database import Database, Settings, database_error
from storage.models import Payment

logger = logging.getLogger("uvicorn.error.payment")


def record_payment(
    db: Database, order: CheckoutRequest, key: str
) -> tuple[int, PaymentResult]:
    """A conflicting insert waits for the first transaction to finish."""
    status = "paid" if order.scenario == "approve" else "declined"
    with db.sessions.begin() as session:
        statement = (
            insert(Payment)
            .values(
                payment_id=uuid4(),
                order_id=order.order_id,
                key=key,
                amount_paise=order.amount_paise,
                status="pending",
            )
            .on_conflict_do_nothing()
            .returning(Payment)
        )
        payment = session.scalar(statement)
        if payment is not None:
            payment.status = status
            code = 201
        else:
            payment = session.scalar(
                select(Payment).where(Payment.order_id == order.order_id)
            )
            if (
                payment is None
                or payment.key != key
                or payment.amount_paise != order.amount_paise
                or payment.status != status
            ):
                raise HTTPException(
                    409, "Order ID or key already used with different details."
                )
            code = 200
        result = PaymentResult.model_validate(payment, from_attributes=True)

    if status == "declined":
        code = 402
    return code, result


def create_app() -> FastAPI:
    @asynccontextmanager
    async def lifespan(app: FastAPI):
        app.state.db = Database(Settings(), "payment")
        try:
            yield
        finally:
            app.state.db.close()

    app = FastAPI(title="ResolveAI-X Payment", version=VERSION, lifespan=lifespan)
    app.add_exception_handler(RequestValidationError, invalid_request)
    app.add_exception_handler(SQLAlchemyError, database_error)

    @app.get("/health")
    async def health() -> Health:
        return Health(service="payment")

    @app.get("/ready")
    def ready():
        if not app.state.db.ready(Payment):
            raise HTTPException(503, "Payment database unavailable.")
        return {"status": "ready", "database": "ok"}

    @app.post(
        "/payments",
        status_code=201,
        responses={
            200: {"model": PaymentResult},
            402: {"model": PaymentResult},
            409: {"model": ErrorResponse, "description": "Order ID or key conflict"},
            422: {"model": ErrorResponse, "description": "Invalid request"},
            503: {"model": ErrorResponse, "description": "Database unavailable"},
        },
    )
    def process_payment(
        order: CheckoutRequest,
        response: Response,
        idempotency_key: IdempotencyKey = None,
    ) -> PaymentResult:
        key = order.bind_key(idempotency_key, "payment")
        code, result = record_payment(app.state.db, order, key)
        response.status_code = code
        logger.info(
            "Synthetic payment order_id=%s status=%s", order.order_id, result.status
        )
        return result

    return app


app = create_app()
