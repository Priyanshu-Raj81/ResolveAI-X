"""Verify the telemetry boundary and the incident lifecycle."""

import asyncio
import json
import secrets

import httpx
import pytest
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter
from sqlalchemy.exc import TimeoutError as PoolTimeout

from control.main import create_app as control_app
from order_service.main import create_app as order_app
from payment_service.main import create_app as payment_app
from tests.client import client_for

MARKER = "private@example.invalid"
WEBHOOK = "/webhooks/alertmanager"


def notification(status="firing", name="RedisUnavailable", value="0"):
    return {
        "alerts": [
            {
                "status": status,
                "startsAt": "2026-12-30T12:00:00Z",
                "labels": {"job": "order", "alertname": name, "password": MARKER},
                "annotations": {"observed": value, "summary": MARKER},
                "generatorURL": MARKER,
            }
        ]
    }


@pytest.mark.anyio
async def test_incident_lifecycle(tmp_path, capsys):
    path = tmp_path / "journal.db"
    token = secrets.token_hex(32)
    headers = {"Authorization": "Bearer " + token}
    async with client_for(control_app(path, token)) as client:
        assert (await client.get("/ready")).status_code == 200
        assert (await client.post(WEBHOOK, json=notification())).status_code == 401
        assert (
            await client.patch("/incidents/1", json={"status": "resolved"})
        ).status_code == 401
        assert (await client.get("/incidents/1")).status_code == 404
        client.headers.update(headers)
        requests = [client.post(WEBHOOK, json=notification()) for _ in range(5)]
        replies = await asyncio.gather(*requests)
        assert all(r.json() == {"incident_ids": [1]} for r in replies)
        assert len((await client.get("/incidents")).json()) == 1
        url = "/incidents/1"
        assert (await client.patch(url, json={"status": "acknowledged"})).is_success
        assert (await client.patch(url, json={"status": "resolved"})).status_code == 409
        assert (await client.post(WEBHOOK, json=notification("resolved"))).is_success
        assert (await client.patch(url, json={"status": "resolved"})).is_success
        assert (await client.post(WEBHOOK, json=notification())).is_success
        assert (await client.post(WEBHOOK, json=notification("resolved"))).is_success
    async with client_for(control_app(path, token)) as client:
        record = (await client.get(url)).json()
        assert record["severity"] == "warning"
        assert record["metric"] == "rx_redis_available"
        assert record["status"] == "resolved"
        assert [row["status"] for row in record["timeline"]] == [
            "open",
            "acknowledged",
            "recovering",
            "resolved",
        ]
    logs = capsys.readouterr().out
    assert MARKER not in logs and token not in logs
    assert MARKER.encode() not in path.read_bytes()


@pytest.mark.anyio
async def test_reject_untrusted_fields(tmp_path):
    token = secrets.token_hex(32)
    async with client_for(control_app(tmp_path / "incidents", token)) as client:
        client.headers.update({"Authorization": "Bearer " + token})
        for payload in [
            notification(name=MARKER),
            notification(value=MARKER),
            notification(value="NaN"),
            notification(status="other"),
        ]:
            response = await client.post(WEBHOOK, json=payload)
            assert response.status_code == 422 and MARKER not in response.text
        assert (await client.get("/incidents")).json() == []
        assert (
            await client.post(
                WEBHOOK, json=notification(name="HighLatency", value="2.5")
            )
        ).is_success
        assert "2.500 seconds" in (await client.get("/incidents/1")).json()["diagnosis"]


@pytest.mark.anyio
async def test_correlated_checkout(capsys):
    payment = payment_app()
    order = order_app(httpx.ASGITransport(app=payment))
    exporter = InMemorySpanExporter()
    for app in (order, payment):
        app.state.traces.add_span_processor(SimpleSpanProcessor(exporter))

    async with (
        payment.router.lifespan_context(payment),
        order.router.lifespan_context(order),
        httpx.AsyncClient(
            transport=httpx.ASGITransport(app=order), base_url="http://order"
        ) as client,
    ):
        response = await client.post(
            "/orders",
            json={"amount_paise": 1400},
            headers={"authorization": MARKER, "x-request-id": MARKER},
        )
        assert response.status_code == 201
        invalid = await client.get("/orders/" + MARKER + "?password=" + MARKER)
        assert invalid.status_code == 422
        metrics = (await client.get("/metrics")).text
        assert 'rx_http_requests_total{endpoint="/orders",status="201"} 1.0' in metrics
        assert 'rx_http_failures_total{endpoint="/orders/{order_id}"} 1.0' in metrics
        for gauge in (
            "rx_db_available",
            "rx_redis_available",
            "rx_payment_available",
            "rx_service_available",
        ):
            assert gauge + " 1.0" in metrics
        assert "rx_active_requests 0.0" in metrics
        assert "rx_db_connections 0.0" in metrics
    logs = capsys.readouterr().out
    spans = exporter.get_finished_spans()
    assert MARKER not in logs + metrics + str([s.to_json() for s in spans])
    trace = response.headers["x-trace-id"]
    rows = [json.loads(line) for line in logs.splitlines() if trace in line]
    assert {r["service"] for r in rows} == {"order", "payment"}
    assert all(r["request_id"] == response.headers["x-request-id"] for r in rows)
    checkout = {s.name: s for s in spans if s.context.trace_id == int(trace, 16)}
    assert (
        checkout["payment /payments"].parent.span_id
        == checkout["payment POST /payments"].context.span_id
    )
    assert "postgresql transaction" in checkout and "redis DELETE" in checkout


@pytest.mark.anyio
async def test_pool_timeout_metric_and_safe_log(monkeypatch, capsys):
    def fail(*args):
        raise PoolTimeout(MARKER)

    monkeypatch.setattr("payment_service.main.record_payment", fail)
    async with client_for(payment_app()) as client:
        response = await client.post("/payments", json={"amount_paise": 1})
        assert response.status_code == 503
        metrics = (await client.get("/metrics")).text
        assert "rx_db_timeouts_total 1.0" in metrics
    log = capsys.readouterr().out
    assert MARKER not in log + metrics + response.text
    assert json.loads(log)["error"] == "unavailable"


@pytest.mark.anyio
async def test_recurrence_is_a_new_incident(tmp_path):
    token = secrets.token_hex(32)
    async with client_for(control_app(tmp_path / "incidents", token)) as client:
        client.headers.update({"Authorization": "Bearer " + token})
        first = notification("resolved")
        assert (await client.post(WEBHOOK, json=first)).json() == {"incident_ids": [1]}
        next_event = notification()
        next_event["alerts"][0]["startsAt"] = "2026-12-31T00:00:00Z"
        assert (await client.post(WEBHOOK, json=next_event)).json() == {
            "incident_ids": [2]
        }
        assert (await client.get("/incidents/1")).json()["status"] == "recovering"
        assert (await client.get("/incidents/2")).json()["status"] == "open"
