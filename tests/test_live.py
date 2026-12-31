"""Run both apps over real HTTP on isolated loopback ports."""

import socket
import time
from collections.abc import Iterator
from contextlib import contextmanager
from threading import Thread
from uuid import uuid4

import httpx
import uvicorn
from fastapi import FastAPI

from order_service.main import create_app as create_order_app
from payment_service.main import create_app as create_payment_app


@contextmanager
def serve(app: FastAPI) -> Iterator[str]:
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        port = listener.getsockname()[1]
        server = uvicorn.Server(uvicorn.Config(app, log_level="warning", ws="none"))
        thread = Thread(target=server.run, kwargs={"sockets": [listener]}, daemon=True)
        thread.start()
        try:
            deadline = time.monotonic() + 10
            while not server.started:
                if not thread.is_alive() or time.monotonic() >= deadline:
                    raise RuntimeError("Local API did not start")
                time.sleep(0.02)
            yield f"http://127.0.0.1:{port}"
        finally:
            server.should_exit = True
            thread.join(timeout=10)
            assert not thread.is_alive()


def test_checkout_over_http(monkeypatch):
    monkeypatch.setenv("PAYMENT_TIMEOUT_SECONDS", "3")
    with serve(create_payment_app()) as payment_url:
        monkeypatch.setenv("PAYMENT_SERVICE_URL", payment_url)
        with (
            serve(create_order_app()) as order_url,
            httpx.Client(base_url=order_url, trust_env=False) as client,
        ):
            payment_health = client.get(payment_url + "/health")
            assert payment_health.json()["service"] == "payment"
            assert client.get("/health").json()["service"] == "order"
            assert "Submit test order" in client.get("/").text

            order = {"order_id": str(uuid4()), "amount_paise": 12500}
            first = client.post("/orders", json=order)
            assert first.status_code == 201
            assert first.json()["status"] == "confirmed"
            assert first.json()["payment"]["amount_paise"] == 12500

            retry = client.post("/orders", json=order)
            assert retry.status_code == 200
            assert retry.json() == first.json()

            decline = client.post(
                "/orders", json={"amount_paise": 99, "scenario": "decline"}
            )
            assert decline.status_code == 402
            assert decline.json()["payment"]["status"] == "declined"


def test_real_payment_timeout(monkeypatch):
    # A listening socket with no application answering simulates a hung peer.
    with socket.socket() as stalled:
        stalled.bind(("127.0.0.1", 0))
        stalled.listen(1)
        port = stalled.getsockname()[1]
        monkeypatch.setenv("PAYMENT_SERVICE_URL", f"http://127.0.0.1:{port}")
        monkeypatch.setenv("PAYMENT_TIMEOUT_SECONDS", "0.2")
        with serve(create_order_app()) as url:
            with httpx.Client(base_url=url, trust_env=False) as client:
                reply = client.post("/orders", json={"amount_paise": 500})
                assert reply.status_code == 504
                assert reply.json() == {"detail": "Payment service timed out."}
