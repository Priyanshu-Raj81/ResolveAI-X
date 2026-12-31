"""Real database, Redis and transaction boundary tests."""

import asyncio
import socket
from contextlib import asynccontextmanager
from uuid import UUID, uuid4

import httpx
import pytest
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from checkout import CheckoutRequest
from order_service import store
from order_service.cache import KEY
from order_service.main import create_app as create_order
from payment_service.main import create_app as create_payment
from storage.database import Database, Settings
from storage.models import Order, OrderKey, Payment
from tests.client import client_for

pytestmark = pytest.mark.anyio


@asynccontextmanager
async def checkout():
    payment = create_payment()
    order = create_order(httpx.ASGITransport(app=payment))
    async with payment.router.lifespan_context(payment), client_for(order) as client:
        yield client, order.state, payment.state


async def test_pool_rollback_and_service_roles():
    db = Database(Settings(), "order")
    try:
        assert db.ready(Order, OrderKey)
        assert not db.ready(Payment)
        order_id = uuid4()
        with pytest.raises(IntegrityError):
            with db.sessions.begin() as session:
                order = Order(
                    order_id=order_id,
                    amount_paise=50,
                    scenario="approve",
                    status="pending",
                )
                session.add(order)
                session.flush()
                order.status = "confirmed"  # Missing payment ID violates the check.
        with db.sessions() as session:
            assert session.get(Order, order_id) is None
        assert db.engine.pool.checkedout() == 0
        assert db.ready(Order)
    finally:
        db.close()


async def test_concurrent_duplicates_and_restart():
    headers = {"Idempotency-Key": uuid4().hex}
    payload = {"amount_paise": 12500}
    async with checkout() as (client, orders, payments):
        assert not payments.db.ready(Order)
        replies = await asyncio.gather(
            *[client.post("/orders", headers=headers, json=payload) for _ in range(6)]
        )
        assert sorted(reply.status_code for reply in replies) == [200] * 5 + [201]
        first = replies[0].json()
        assert all(reply.json() == first for reply in replies)
        order_id = UUID(first["order_id"])
        with orders.db.sessions() as session:
            order = session.get(Order, order_id)
            assert order.status == "confirmed"
            assert order.updated_at >= order.created_at
            binding = session.get(OrderKey, headers["Idempotency-Key"])
            assert binding.order_id == order_id
        with payments.db.sessions() as session:
            payments_for_order = select(Payment).where(Payment.order_id == order_id)
            payment = session.scalars(payments_for_order).one()
            assert payment.payment_id == order.payment_id
            assert payment.status == "paid"
        assert orders.db.engine.pool.checkedout() == 0
        assert payments.db.engine.pool.checkedout() == 0

    async with checkout() as (client, orders, payments):
        replay = await client.post("/orders", json=payload, headers=headers)
        assert replay.status_code == 200
        assert replay.json() == first
        different = uuid4()
        conflict = await client.post(
            "/orders", json=payload | {"order_id": str(different)}, headers=headers
        )
        assert conflict.status_code == 409
        with orders.db.sessions() as session:
            assert session.get(Order, different) is None
        changed = await client.post(
            "/orders", json={"amount_paise": 500}, headers=headers
        )
        assert changed.status_code == 409


async def test_lost_reply_reconciles_existing_payment():
    order_id = uuid4()
    payment = create_payment()
    async with client_for(payment) as remote:

        async def lose_reply(request):
            reply = await remote.send(request)
            if reply.status_code == 201:
                raise httpx.ReadTimeout("Reply lost after payment commit")
            return reply

        order = create_order(httpx.MockTransport(lose_reply))
        async with client_for(order) as client:
            result = await client.post(
                "/orders", json={"order_id": str(order_id), "amount_paise": 250}
            )
            assert result.status_code == 504
            path = f"/orders/{order_id}"
            assert (await client.get(path)).json()["status"] == "uncertain"
            with payment.state.db.sessions() as session:
                paid = session.scalars(
                    select(Payment).where(Payment.order_id == order_id)
                ).one()
                assert paid.status == "paid"
            recovered = await client.post(path + "/reconcile")
            assert recovered.status_code == 200
            assert recovered.json()["payment"]["payment_id"] == str(paid.payment_id)
            store.finish(order.state.db, order_id, "uncertain")
            assert (await client.get(path)).json()["status"] == "confirmed"
            assert (await client.post(path + "/reconcile")).json() == recovered.json()


async def test_reconcile_crash_before_payment():
    async with checkout() as (client, orders, payments):
        request = CheckoutRequest(amount_paise=425, scenario="decline")
        store.reserve(orders.db, request, str(request.order_id))
        result = await client.post(f"/orders/{request.order_id}/reconcile")
        assert result.status_code == 402
        assert store.read_order(orders.db, request.order_id).status == "declined"
        assert (await client.post(f"/orders/{uuid4()}/reconcile")).status_code == 404


async def test_payment_key():
    headers = {"Idempotency-Key": uuid4().hex}
    async with client_for(create_payment()) as client:
        first = await client.post(
            "/payments", json={"amount_paise": 22}, headers=headers
        )
        assert first.status_code == 201
    async with client_for(create_payment()) as client:
        retry = await client.post(
            "/payments", json={"amount_paise": 22}, headers=headers
        )
        assert retry.status_code == 200
        assert retry.json() == first.json()
        invalid = await client.post(
            "/payments",
            json={"amount_paise": 22},
            headers={"Idempotency-Key": "spaces not allowed"},
        )
        assert invalid.status_code == 422


async def test_cache_invalidation_and_expiration():
    async with checkout() as (client, orders, payments):
        path = "/operations/order-counts"
        orders.cache.invalidate()
        initial = await client.get(path)
        assert initial.headers["x-cache"] == "miss"
        assert (await client.get(path)).headers["x-cache"] == "hit"
        assert 0 < orders.cache.client.ttl(KEY) <= 30
        posted = await client.post("/orders", json={"amount_paise": 20})
        assert posted.status_code == 201
        assert orders.cache.client.get(KEY) is None
        orders.cache.ttl = 1
        changed = await client.get(path)
        assert changed.json()["confirmed"] == initial.json().get("confirmed", 0) + 1
        await asyncio.sleep(1.1)
        assert (await client.get(path)).headers["x-cache"] == "miss"


async def test_redis_down(monkeypatch):
    with socket.socket() as unused:
        unused.bind(("127.0.0.1", 0))
        monkeypatch.setenv("RX_REDIS_PORT", str(unused.getsockname()[1]))
        async with checkout() as (client, orders, payments):
            ready = await client.get("/ready")
            assert ready.status_code == 200
            assert ready.json()["redis"] == "degraded"
            assert (
                await client.post("/orders", json={"amount_paise": 123})
            ).status_code == 201
            result = await client.get("/operations/order-counts")
            assert result.headers["x-cache"] == "bypass"
            assert result.json() == store.status_counts(orders.db)


@pytest.mark.parametrize(
    ("factory", "path"), [(create_payment, "/payments"), (create_order, "/orders")]
)
async def test_database_down(factory, path, monkeypatch):
    with socket.socket() as unused:
        unused.bind(("127.0.0.1", 0))
        monkeypatch.setenv("RX_DB_PORT", str(unused.getsockname()[1]))
        async with client_for(factory()) as client:
            assert (await client.get("/health")).status_code == 200
            assert (await client.get("/ready")).status_code == 503
            result = await client.post(path, json={"amount_paise": 1})
            assert result.status_code == 503
            assert "password" not in result.text


async def test_missing_payment_dependency():
    transport = httpx.MockTransport(lambda request: httpx.Response(503))
    async with client_for(create_order(transport)) as client:
        assert (await client.get("/health")).status_code == 200
        assert (await client.get("/ready")).status_code == 503


async def test_concurrent_payment_requests():
    order_id = uuid4()
    body = {"order_id": str(order_id), "amount_paise": 400}
    payment = create_payment()
    async with client_for(payment) as client:
        replies = await asyncio.gather(
            *[client.post("/payments", json=body) for _ in range(6)]
        )
        assert sorted(reply.status_code for reply in replies) == [200] * 5 + [201]
        assert len({reply.json()["payment_id"] for reply in replies}) == 1
        assert payment.state.db.engine.pool.checkedout() == 0


async def test_order_write_failure_after_payment_commit(monkeypatch):
    order_id = uuid4()
    async with checkout() as (client, orders, payments):
        with monkeypatch.context() as patch:

            def fail_update(*args):
                raise IntegrityError("update", {}, RuntimeError("test failure"))

            patch.setattr(store, "finish", fail_update)
            result = await client.post(
                "/orders", json={"order_id": str(order_id), "amount_paise": 88}
            )
            assert result.status_code == 503
            assert store.read_order(orders.db, order_id).status == "pending"
        with payments.db.sessions() as session:
            paid = session.scalars(
                select(Payment).where(Payment.order_id == order_id)
            ).one()
        recovered = await client.post(f"/orders/{order_id}/reconcile")
        assert recovered.status_code == 200
        assert recovered.json()["payment"]["payment_id"] == str(paid.payment_id)


@pytest.mark.parametrize(
    ("data", "expected_source"),
    [
        ('{"confirmed": true}', "miss"),
        ('{"pending": -1}', "miss"),
        ('{"unexpected": 5}', "miss"),
        ("{", "bypass"),
    ],
)
async def test_invalid_cached_counts_use_database(data, expected_source):
    async with checkout() as (client, orders, _):
        orders.cache.client.set(KEY, data, ex=30)
        response = await client.get("/operations/order-counts")
        assert response.status_code == 200
        assert response.headers["x-cache"] == expected_source
        assert response.json() == store.status_counts(orders.db)
