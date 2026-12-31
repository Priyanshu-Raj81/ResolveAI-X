"""In-process HTTP tests using the disposable storage fixture."""

import json
from uuid import UUID, uuid4

import httpx
import pytest

from checkout import VERSION, ErrorResponse
from order_service.main import create_app as create_order_app
from payment_service.main import create_app as create_payment_app
from tests.client import client_for

pytestmark = pytest.mark.anyio


@pytest.fixture(autouse=True)
def local_settings(monkeypatch):
    monkeypatch.setenv("PAYMENT_SERVICE_URL", "http://synthetic.test:9000")
    monkeypatch.setenv("PAYMENT_TIMEOUT_SECONDS", "1.5")


def unexpected_call(request):
    pytest.fail("Payment call was not expected")


def order_app(handler=unexpected_call):
    return create_order_app(httpx.MockTransport(handler))


@pytest.mark.parametrize("service", ["payment", "order"])
async def test_health(service):
    app = create_payment_app() if service == "payment" else order_app()
    async with client_for(app) as client:
        reply = await client.get("/health")
        assert reply.status_code == 200
        assert reply.json() == {"status": "ok", "service": service, "version": VERSION}
        assert app.openapi()["info"]["version"] == VERSION


@pytest.mark.parametrize("path", ["/orders", "/payments"])
@pytest.mark.parametrize("amount", [0, -10, 1.5, 1.0, True, "100", None, 10_000_001])
async def test_invalid_amount(path, amount):
    app = order_app() if path == "/orders" else create_payment_app()
    async with client_for(app) as client:
        reply = await client.post(path, json={"amount_paise": amount})
        assert reply.status_code == 422


@pytest.mark.parametrize("path", ["/orders", "/payments"])
@pytest.mark.parametrize(
    "body",
    [
        {},
        {"amount_paise": 1, "order_id": "invalid"},
        {"amount_paise": 1, "scenario": "unexpected"},
        {"amount_paise": 1, "extra": "never-echo-this"},
    ],
)
async def test_invalid_payload(path, body):
    app = order_app() if path == "/orders" else create_payment_app()
    async with client_for(app) as client:
        reply = await client.post(path, json=body)
        assert reply.status_code == 422
        assert "never-echo-this" not in reply.text
        assert ErrorResponse.model_validate(reply.json()).detail
        responses = app.openapi()["paths"][path]["post"]["responses"]
        schema = responses["422"]["content"]["application/json"]["schema"]
        assert schema["$ref"] == "#/components/schemas/ErrorResponse"


async def test_payment_retry_and_conflict():
    async with client_for(create_payment_app()) as client:
        body = {"amount_paise": 1, "order_id": str(uuid4())}
        first = await client.post("/payments", json=body)
        assert first.status_code == 201
        assert first.json()["status"] == "paid"
        assert first.json()["order_id"] == body["order_id"]
        assert UUID(first.json()["payment_id"]).version == 4
        retry = await client.post("/payments", json=body)
        assert retry.status_code == 200
        assert retry.json() == first.json()
        for changes in [{"amount_paise": 2}, {"scenario": "decline"}]:
            conflict = await client.post("/payments", json=body | changes)
            assert conflict.status_code == 409


def payment_payload(request):
    sent = json.loads(request.content)
    return {
        "order_id": sent["order_id"],
        "payment_id": str(uuid4()),
        "status": "paid",
        "amount_paise": sent["amount_paise"],
    }


async def test_confirmed_order_and_client_settings():
    def pay(request):
        assert request.method == "POST"
        assert str(request.url) == "http://synthetic.test:9000/payments"
        assert request.extensions["timeout"]["read"] == 1.5
        assert json.loads(request.content)["amount_paise"] == 10_000_000
        return httpx.Response(201, json=payment_payload(request))

    async with client_for(order_app(pay)) as client:
        reply = await client.post("/orders", json={"amount_paise": 10_000_000})
        assert reply.status_code == 201
        result = reply.json()
        assert result["status"] == "confirmed"
        assert result["payment"]["order_id"] == result["order_id"]
        assert result["payment"]["status"] == "paid"


@pytest.mark.parametrize(
    ("error", "expected"),
    [
        (httpx.ConnectError, 503),
        (httpx.ReadTimeout, 504),
        (httpx.ConnectTimeout, 504),
    ],
)
async def test_payment_transport_failure(error, expected):
    def fail(request):
        raise error("internal-only", request=request)

    async with client_for(order_app(fail)) as client:
        reply = await client.post("/orders", json={"amount_paise": 999})
        assert reply.status_code == expected
        assert "internal-only" not in reply.text
        assert "payment" not in reply.json()


@pytest.mark.parametrize(
    ("status", "expected"), [(500, 502), (503, 503), (302, 502), (409, 409)]
)
async def test_payment_error_status(status, expected):
    def fail(request):
        return httpx.Response(status, text="internal-only")

    async with client_for(order_app(fail)) as client:
        reply = await client.post("/orders", json={"amount_paise": 999})
        assert reply.status_code == expected
        assert "internal-only" not in reply.text


@pytest.mark.parametrize(
    "changes",
    [
        {"status": "declined"},
        {"status": "unknown"},
        {"amount_paise": 98},
        {"amount_paise": "99"},
        {"order_id": str(uuid4())},
        {"payment_id": None},
        {"unexpected": True},
    ],
)
async def test_inconsistent_payment(changes):
    def mismatch(request):
        return httpx.Response(201, json=payment_payload(request) | changes)

    async with client_for(order_app(mismatch)) as client:
        reply = await client.post("/orders", json={"amount_paise": 99})
        assert reply.status_code == 502


@pytest.mark.parametrize(
    "reply",
    [
        httpx.Response(201, content=b"{", headers={"content-type": "application/json"}),
        httpx.Response(201, json={}),
        httpx.Response(201, text="ok"),
    ],
)
async def test_invalid_response(reply):
    async with client_for(order_app(lambda request: reply)) as client:
        result = await client.post("/orders", json={"amount_paise": 99})
        assert result.status_code == 502
        assert result.json() == {"detail": "Invalid payment service response."}


async def test_declined_order():
    payment = create_payment_app()
    app = create_order_app(httpx.ASGITransport(app=payment))
    async with payment.router.lifespan_context(payment), client_for(app) as client:
        reply = await client.post(
            "/orders", json={"amount_paise": 100, "scenario": "decline"}
        )
        assert reply.status_code == 402
        assert reply.json()["status"] == "declined"
        assert reply.json()["payment"]["status"] == "declined"


@pytest.mark.parametrize("body", [[], None, {"status": "starting"}])
async def test_unexpected_payment_readiness_body(body):
    def readiness(request):
        return httpx.Response(200, json=body)

    async with client_for(order_app(readiness)) as client:
        reply = await client.get("/ready")
        assert reply.status_code == 503
        assert reply.json() == {"detail": "Payment not ready."}


async def test_paid_reply_for_decline_scenario_is_rejected():
    def incorrect_approval(request):
        return httpx.Response(201, json=payment_payload(request))

    async with client_for(order_app(incorrect_approval)) as client:
        reply = await client.post(
            "/orders", json={"amount_paise": 250, "scenario": "decline"}
        )
        assert reply.status_code == 502
        assert reply.json() == {"detail": "Invalid payment service response."}


async def test_completed_order_retry_skips_payment():
    calls = 0

    def pay_once(request):
        nonlocal calls
        calls += 1
        return httpx.Response(201, json=payment_payload(request))

    body = {"amount_paise": 175, "order_id": str(uuid4())}
    async with client_for(order_app(pay_once)) as client:
        first = await client.post("/orders", json=body)
        replay = await client.post("/orders", json=body)
        assert first.status_code == 201
        assert replay.status_code == 200
        assert replay.json() == first.json()
        assert calls == 1
