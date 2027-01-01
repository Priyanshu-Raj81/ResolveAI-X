"""Short Order transactions, with no network calls to Payment inside them."""

from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert

from checkout import CheckoutRequest, PaymentResult
from observability.tracing import dependency_span
from storage.database import Database
from storage.models import Order, OrderKey


def reserve(db: Database, request: CheckoutRequest, key: str) -> Order:
    """Reserve the order and its retry key together, or roll back both."""
    insert_order = (
        insert(Order)
        .values(
            order_id=request.order_id,
            amount_paise=request.amount_paise,
            scenario=request.scenario,
            status="pending",
        )
        .on_conflict_do_nothing()
    )
    insert_key = (
        insert(OrderKey)
        .values(key=key, order_id=request.order_id)
        .on_conflict_do_nothing()
    )
    with dependency_span("postgresql transaction"), db.sessions.begin() as session:
        session.execute(insert_order)
        session.execute(insert_key)
        order = session.get(Order, request.order_id)
        binding = session.get(OrderKey, key)
        if (
            order is None
            or binding is None
            or binding.order_id != request.order_id
            or order.amount_paise != request.amount_paise
            or order.scenario != request.scenario
        ):
            # Roll back even a newly inserted order if the key belongs elsewhere.
            raise HTTPException(
                409, "Order ID or key already used with different details."
            )
        return order


def read_order(db: Database, order_id: UUID) -> Order:
    with dependency_span("postgresql select"), db.sessions() as session:
        order = session.get(Order, order_id)
        if order is None:
            raise HTTPException(404, "Order not found.")
        return order


def finish(
    db: Database, order_id: UUID, status: str, payment: PaymentResult | None = None
) -> Order:
    with dependency_span("postgresql transaction"), db.sessions.begin() as session:
        order = session.get(Order, order_id, with_for_update=True)
        if order is None:
            raise HTTPException(404, "Order not found.")
        # A late timeout must never overwrite a concurrent successful result.
        if order.status not in ("pending", "uncertain"):
            return order

        order.status = status
        if payment is not None:
            order.payment_id = payment.payment_id
        return order


def status_counts(db: Database) -> dict[str, int]:
    with dependency_span("postgresql select"), db.sessions() as session:
        rows = session.execute(
            select(Order.status, func.count()).group_by(Order.status)
        )
        return {status: count for status, count in rows}
