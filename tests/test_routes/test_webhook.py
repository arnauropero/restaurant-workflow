import pytest
from unittest.mock import AsyncMock, MagicMock, patch
from httpx import AsyncClient, ASGITransport
from app.main import app


def _form(body="Hello", from_="+34600000001", to="+34600000000", sid="SM001", num_media=0):
    return {
        "Body": body,
        "From": f"whatsapp:{from_}",
        "To": f"whatsapp:{to}",
        "MessageSid": sid,
        "NumMedia": str(num_media),
    }


@pytest.fixture
def mock_dependencies():
    """Patch all external dependencies so the webhook test is purely unit-level."""
    with (
        patch("app.routes.webhook.crud.is_message_processed", new_callable=AsyncMock, return_value=False),
        patch("app.routes.webhook.crud.mark_message_processed", new_callable=AsyncMock),
        patch("app.routes.webhook.crud.get_restaurant_by_number", new_callable=AsyncMock,
              return_value=MagicMock(id="rest-001", name="La Trattoria", system_prompt=None,
                                    tool_config={})),
    ):
        yield


@pytest.mark.asyncio
async def test_webhook_returns_accepted(mock_dependencies):
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        resp = await client.post("/webhook", data=_form())
    assert resp.status_code == 200
    assert resp.json()["status"] == "accepted"


@pytest.mark.asyncio
async def test_webhook_duplicate_message():
    with patch("app.routes.webhook.crud.is_message_processed", new_callable=AsyncMock, return_value=True):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            resp = await client.post("/webhook", data=_form())
    assert resp.json()["status"] == "duplicate"


@pytest.mark.asyncio
async def test_webhook_unknown_restaurant():
    with (
        patch("app.routes.webhook.crud.is_message_processed", new_callable=AsyncMock, return_value=False),
        patch("app.routes.webhook.crud.mark_message_processed", new_callable=AsyncMock),
        patch("app.routes.webhook.crud.get_restaurant_by_number", new_callable=AsyncMock, return_value=None),
    ):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            resp = await client.post("/webhook", data=_form())
    assert resp.status_code == 404


@pytest.mark.asyncio
async def test_webhook_empty_body_with_media(mock_dependencies):
    """Media-only messages should be processed with a placeholder text."""
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        resp = await client.post("/webhook", data=_form(body="", num_media=1))
    assert resp.json()["status"] == "accepted"


@pytest.mark.asyncio
async def test_webhook_empty_body_no_media(mock_dependencies):
    """Completely empty messages with no media should be ignored."""
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        resp = await client.post("/webhook", data=_form(body="", num_media=0))
    assert resp.json()["status"] == "ignored"
