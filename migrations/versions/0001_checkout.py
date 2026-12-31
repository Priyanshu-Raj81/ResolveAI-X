"""Create independent checkout tables and runtime roles."""

import sqlalchemy as sa
from alembic import op
from psycopg import sql

from storage.database import Settings

revision = "0001_checkout"
down_revision = None


def timestamps():
    return [
        sa.Column(
            name,
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        )
        for name in ("created_at", "updated_at")
    ]


def upgrade():
    settings = Settings()
    # Role creation is confined to this project's new PostgreSQL cluster.
    connection = op.get_bind().connection.driver_connection
    for service in ("order", "payment"):
        statement = sql.SQL("CREATE ROLE {} LOGIN PASSWORD {}").format(
            sql.Identifier("rx_" + service), sql.Literal(settings.password(service))
        )
        connection.execute(statement)

    op.create_table(
        "orders",
        sa.Column("order_id", sa.Uuid(), primary_key=True),
        sa.Column("amount_paise", sa.Integer(), nullable=False),
        sa.Column("scenario", sa.String(10), nullable=False),
        sa.Column("status", sa.String(12), nullable=False),
        sa.Column("payment_id", sa.Uuid(), unique=True),
        *timestamps(),
        sa.CheckConstraint("amount_paise BETWEEN 1 AND 10000000", name="order_amount"),
        sa.CheckConstraint("scenario IN ('approve','decline')", name="order_scenario"),
        sa.CheckConstraint(
            "status IN ('pending','uncertain','confirmed','declined','conflict')",
            name="order_status",
        ),
        sa.CheckConstraint(
            "(status IN ('confirmed','declined')) = (payment_id IS NOT NULL)",
            name="order_result",
        ),
    )
    op.create_index("ix_orders_status_updated", "orders", ["status", "updated_at"])
    op.create_table(
        "order_keys",
        sa.Column("key", sa.String(128), primary_key=True),
        sa.Column(
            "order_id",
            sa.Uuid(),
            sa.ForeignKey("orders.order_id"),
            nullable=False,
            unique=True,
        ),
        *timestamps(),
    )
    op.create_table(
        "payments",
        sa.Column("payment_id", sa.Uuid(), primary_key=True),
        sa.Column("order_id", sa.Uuid(), nullable=False, unique=True),
        sa.Column("key", sa.String(128), nullable=False, unique=True),
        sa.Column("amount_paise", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(10), nullable=False),
        *timestamps(),
        sa.CheckConstraint(
            "amount_paise BETWEEN 1 AND 10000000", name="payment_amount"
        ),
        sa.CheckConstraint(
            "status IN ('pending','paid','declined')", name="payment_status"
        ),
    )
    op.create_index("ix_payments_status_created", "payments", ["status", "created_at"])
    op.execute("GRANT SELECT, INSERT ON orders, order_keys TO rx_order")
    op.execute("GRANT UPDATE (payment_id, status, updated_at) ON orders TO rx_order")
    op.execute("GRANT SELECT, INSERT ON payments TO rx_payment")
    op.execute("GRANT UPDATE (status, updated_at) ON payments TO rx_payment")


def downgrade():
    op.drop_table("payments")
    op.drop_table("order_keys")
    op.drop_table("orders")
    op.execute("DROP ROLE rx_order, rx_payment")
