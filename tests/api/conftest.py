from collections.abc import AsyncGenerator

import pytest
from httpx import ASGITransport, AsyncClient

from marmolada.api.main import app


@pytest.fixture
async def client() -> AsyncGenerator[AsyncClient]:
    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://marmolada.example.net"
    ) as client:
        yield client


@pytest.fixture(autouse=True)
def reset_dependency_overrides():
    yield

    app.dependency_overrides = {}
