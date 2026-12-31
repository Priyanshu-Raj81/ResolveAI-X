# Checkout storage

One dedicated PostgreSQL cluster hosts `resolveai_x_db` for this local demo.
Alembic owns the schema. The API containers receive separate login roles.
The dashed link below represents correlation over HTTP, with no cross-service
foreign key. An order can exist before Payment starts, and the standalone
Payment endpoint also works without an Order row.

```mermaid
erDiagram
    ORDERS ||--|| ORDER_KEYS : binds
    ORDERS o|..o| PAYMENTS : correlates
    ORDERS {
        uuid order_id PK
        integer amount_paise
        varchar scenario
        varchar status
        uuid payment_id UK "nullable until settled"
        timestamptz created_at
        timestamptz updated_at
    }
    ORDER_KEYS {
        varchar key PK
        uuid order_id FK,UK
        timestamptz created_at
        timestamptz updated_at
    }
    PAYMENTS {
        uuid payment_id PK
        uuid order_id UK
        varchar key UK
        integer amount_paise
        varchar status
        timestamptz created_at
        timestamptz updated_at
    }
```

| Role | Allowed operations |
| --- | --- |
| rx_order | Select and insert orders and order_keys. Update only status, payment_id and updated_at on orders |
| rx_payment | Select and insert payments. Update only status and updated_at on payments |
| rx_admin | Initialize and migrate the dedicated cluster. Keep out of API containers |

Both amount checks enforce 1 through 10,000,000 integer paise. PostgreSQL
indexes primary keys and unique columns. Additional indexes on orders
(status, updated_at) and payments (status, created_at) support finding old
unresolved work and reviewing outcomes. Timestamps use the database clock
with time zones. SQLAlchemy refreshes updated_at on changes.

## Transaction boundaries

1. Order reserves an order ID and one key in a single transaction. Unique
   constraints serialize competing inserts. A payload mismatch returns 409
   and rolls back the attempted binding, including a newly inserted order.
2. Order releases the connection before calling Payment. Payment uses the
   order ID as its own retry key for this call. In its transaction it inserts
   a pending row and applies the simulated outcome. Competing calls can
   retrieve only a committed result. The simulation performs no external charge.
3. Order validates the returned ID, amount and outcome. A short row lock
   protects the final update. It stores the payment ID for confirmed or
   declined orders. An error arriving late cannot undo a terminal state.
4. If the result is lost, the order becomes uncertain. A crash or a failed
   final database write can leave it pending. Replaying the original request
   or reconciling the order uses the same Payment identity. This may complete
   an operation that never reached Payment. A conflict requires inspection.

Redis stores a short-lived JSON map of status counts. It contains no order
IDs, keys, amounts or payment records. The Order API invalidates it after
writes. Concurrent reads and invalidation failures can leave the aggregate
stale until its TTL expires. All individual order reads, payment decisions,
deduplication and reconciliation use PostgreSQL.

See the [Phase 2 runbook](../development/phase_02.md) for setup and recovery.
