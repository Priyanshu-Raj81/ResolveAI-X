"""Use the same asynchronous backend with or without the Docker fixture."""

import pytest


@pytest.fixture
def anyio_backend():
    return "asyncio"
