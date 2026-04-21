import pytest
from httpx import AsyncClient, ASGITransport
from unittest.mock import AsyncMock, patch
from app.main import app


@pytest.fixture
async def client():
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
        yield c


@pytest.fixture
def mock_anthropic():
    with patch("app.llm.client._client") as mock:
        mock.messages.create = AsyncMock()
        yield mock


@pytest.fixture
def mock_db():
    with patch("app.db.session.AsyncSessionLocal") as mock:
        yield mock
