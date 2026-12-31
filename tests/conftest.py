"""Run against a new local Compose project, never the development database."""

import os
import secrets
import subprocess
from pathlib import Path
from uuid import uuid4

import pytest
from alembic import command
from alembic.config import Config

from storage.database import Settings

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="session", autouse=True)
def isolated_storage():
    project = "resolveai-x-test-" + uuid4().hex[:12]
    host = (
        "npipe:////./pipe/docker_engine"
        if os.name == "nt"
        else "unix:///var/run/docker.sock"
    )
    command_line = [
        "docker",
        "--host",
        host,
        "compose",
        "-f",
        "compose.test.yaml",
        "-p",
        project,
    ]

    def compose(*args):
        return subprocess.check_output(
            [*command_line, *args], cwd=ROOT, text=True
        ).strip()

    def local_port(service, port):
        binding = compose("port", service, str(port))
        address, _, number = binding.rpartition(":")
        assert address == "127.0.0.1" and number.isdigit()
        return number

    with pytest.MonkeyPatch.context() as env:
        for name in ("ADMIN", "ORDER", "PAYMENT", "REDIS"):
            env.setenv(f"RX_{name}_PASSWORD", secrets.token_hex(32))
        env.setenv("RX_DB_NAME", "resolveai_x_test")
        env.setenv("RX_DB_HOST", "127.0.0.1")
        env.setenv("RX_REDIS_HOST", "127.0.0.1")
        env.setenv("RX_CACHE_TTL", "30")
        try:
            compose("up", "-d", "--wait", "--wait-timeout", "300")
            env.setenv("RX_DB_PORT", local_port("db", 5432))
            env.setenv("RX_REDIS_PORT", local_port("redis", 6379))
            assert Settings().db_name == "resolveai_x_test"
            config = Config(str(ROOT / "alembic.ini"))
            command.upgrade(config, "head")
            command.check(config)
            yield
        finally:
            compose("down", "--volumes", "--timeout", "5")


@pytest.fixture
def anyio_backend():
    return "asyncio"
