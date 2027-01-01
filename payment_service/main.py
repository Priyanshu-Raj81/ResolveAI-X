"""Simulate a payment inside a transaction owned by Payment."""

from contextlib import asynccontextmanager
from uuid import uuid4

from fastapi import FastAPI, HTTPException, Response
from fastapi.exceptions import RequestValidationError
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from checkout import (
    VERSION,
    CheckoutRequest,
    ErrorResponse,
    Health,
    IdempotencyKey,
    PaymentResult,
    invalid_request,
)
from observability.http import instrument
from observability.tracing import dependency_span
from storage.database import Database, Settings, database_error
from storage.models import Payment


def load_matching_payment(
    session: Session, order: CheckoutRequest, key: str
) -> Payment:
    """A retry must refer to the same order, key, amount and simulated outcome."""
    payment = session.scalar(select(Payment).where(Payment.order_id == order.order_id))
    if (
        payment is None
        or payment.key != key
        or payment.amount_paise != order.amount_paise
        or payment.status != order.expected_payment_status
    ):
        raise HTTPException(409, "Order ID or key already used with different details.")
    return payment


def record_payment(
    db: Database, order: CheckoutRequest, key: str
) -> tuple[int, PaymentResult]:
    """Let PostgreSQL decide which concurrent request creates the payment."""
    insert_payment = (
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
    with dependency_span("postgresql transaction"), db.sessions.begin() as session:
        payment = session.scalar(insert_payment)
        if payment is None:
            payment = load_matching_payment(session, order, key)
            status_code = 200
        else:
            payment.status = order.expected_payment_status
            status_code = 201
        result = PaymentResult.model_validate(payment, from_attributes=True)

    if result.status == "declined":
        return 402, result
    return status_code, result


def create_app() -> FastAPI:
    @asynccontextmanager
    async def lifespan(app: FastAPI):
        app.state.db = Database(Settings(), "payment")
        try:
            yield
        finally:
            app.state.db.close()
            app.state.traces.shutdown()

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
        status_code, result = record_payment(app.state.db, order, key)
        response.status_code = status_code
        return result

    app.state.tables = (Payment,)
    instrument(app, "payment")
    return app


app = create_app()
