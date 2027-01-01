"""Lab-only Order entry point. This file is excluded from API images."""

import asyncio
import os
from contextlib import ExitStack, asynccontextmanager
from pathlib import Path

import httpx
from prometheus_client import Gauge
from pydantic import ValidationError

from order_service.cache import CountsCache
from order_service.main import app
from order_service.payment_client import PaymentSettings
from storage.database import Database, Settings

if os.getenv("RX_DISPOSABLE") != "yes" or Settings().db_name != "resolveai_x_test":
    raise RuntimeError("Requires the disposable lab")

signal = Path("/fixture/current")
valid = Gauge(
    "rx_lab_config_valid",
    "Synthetic settings passed validation",
    registry=app.state.metrics.registry,
)
valid.set(1)
original_lifespan = app.router.lifespan_context


async def delay_checkout(request: httpx.Request):
    if request.url.path == "/payments":
        await asyncio.sleep(1.6)


def rejected_config():
    try:
        PaymentSettings(timeout_seconds=-1)
    except ValidationError:
        valid.set(0)


def hold_connections(stack: ExitStack):
    for _ in range(app.state.db.capacity):
        stack.enter_context(app.state.db.engine.connect())


async def watch():
    state = app.state
    db, cache, client = state.db, state.cache, state.payment_client
    while True:
        await asyncio.sleep(0.5)
        command = signal.read_text().strip()
        if not command:
            continue
        fault = command.split()[0]
        with ExitStack() as stack:
            temporary = None
            try:
                if fault == "redis":
                    state.cache = CountsCache(
                        Settings(redis_host="127.0.0.1", redis_port=1)
                    )
                    stack.callback(state.cache.client.close)
                elif fault == "database":
                    state.db = Database(
                        Settings(db_host="127.0.0.1", db_port=1), "order"
                    )
                    stack.callback(state.db.close)
                elif fault == "payment":
                    temporary = httpx.AsyncClient(
                        base_url="http://127.0.0.1:1", trust_env=False, timeout=1
                    )
                    state.payment_client = temporary
                elif fault == "latency":
                    client.event_hooks["request"].append(delay_checkout)
                    stack.callback(client.event_hooks["request"].remove, delay_checkout)
                elif fault == "pool":
                    await asyncio.to_thread(hold_connections, stack)
                elif fault == "config":
                    rejected_config()
                # Fail safe even if the controller exits without resetting.
                for _ in range(240):
                    await asyncio.sleep(0.5)
                    if signal.read_text().strip() != command:
                        break
            finally:
                state.db, state.cache, state.payment_client = db, cache, client
                valid.set(1)
                if temporary:
                    await temporary.aclose()
        while signal.read_text().strip() == command:
            await asyncio.sleep(0.5)


@asynccontextmanager
async def lab_lifespan(app):
    async with original_lifespan(app):
        task = asyncio.create_task(watch())
        try:
            yield
        finally:
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)


app.router.lifespan_context = lab_lifespan
