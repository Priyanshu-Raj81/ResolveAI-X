"""Tables share a database, but the services never update each other's rows."""

from datetime import datetime
from uuid import UUID

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, String, func
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    pass


class Timestamps:
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class Order(Timestamps, Base):
    __tablename__ = "orders"
    __table_args__ = (
        CheckConstraint("amount_paise BETWEEN 1 AND 10000000", name="order_amount"),
        CheckConstraint("scenario IN ('approve','decline')", name="order_scenario"),
        CheckConstraint(
            "status IN ('pending','uncertain','confirmed','declined','conflict')",
            name="order_status",
        ),
        CheckConstraint(
            "(status IN ('confirmed','declined')) = (payment_id IS NOT NULL)",
            name="order_result",
        ),
        Index("ix_orders_status_updated", "status", "updated_at"),
    )
    order_id: Mapped[UUID] = mapped_column(primary_key=True)
    amount_paise: Mapped[int]
    scenario: Mapped[str] = mapped_column(String(10))
    status: Mapped[str] = mapped_column(String(12))
    payment_id: Mapped[UUID | None] = mapped_column(unique=True)


class OrderKey(Timestamps, Base):
    __tablename__ = "order_keys"
    key: Mapped[str] = mapped_column(String(128), primary_key=True)
    order_id: Mapped[UUID] = mapped_column(ForeignKey("orders.order_id"), unique=True)


class Payment(Timestamps, Base):
    __tablename__ = "payments"
    __table_args__ = (
        CheckConstraint("amount_paise BETWEEN 1 AND 10000000", name="payment_amount"),
        CheckConstraint(
            "status IN ('pending','paid','declined')", name="payment_status"
        ),
        Index("ix_payments_status_created", "status", "created_at"),
    )
    payment_id: Mapped[UUID] = mapped_column(primary_key=True)
    order_id: Mapped[UUID] = mapped_column(unique=True)
    key: Mapped[str] = mapped_column(String(128), unique=True)
    amount_paise: Mapped[int]
    status: Mapped[str] = mapped_column(String(10))
