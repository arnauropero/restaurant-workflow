import pytest
from unittest.mock import AsyncMock, MagicMock, patch
from app.services.twilio import send_whatsapp_message, send_error_message, _chunk


# ── _chunk ────────────────────────────────────────────────────────────────────

def test_chunk_short_message():
    assert _chunk("Hello") == ["Hello"]


def test_chunk_splits_long_message():
    long = "word " * 400  # 2000 chars
    chunks = _chunk(long)
    assert len(chunks) > 1
    for chunk in chunks:
        assert len(chunk) <= 1600


def test_chunk_exact_limit():
    text = "a" * 1600
    assert _chunk(text) == [text]


def test_chunk_over_limit():
    text = "a" * 1601
    chunks = _chunk(text)
    assert len(chunks) == 2


# ── send_whatsapp_message ─────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_send_single_message():
    mock_msg = MagicMock(sid="SM123")

    with patch("app.services.twilio._client") as mock_client:
        mock_client.messages.create.return_value = mock_msg
        sids = await send_whatsapp_message("whatsapp:+1234567890", "Hello!")

    assert sids == ["SM123"]
    mock_client.messages.create.assert_called_once()


@pytest.mark.asyncio
async def test_send_chunked_message():
    mock_msg = MagicMock(sid="SM999")

    with patch("app.services.twilio._client") as mock_client:
        mock_client.messages.create.return_value = mock_msg
        long_body = "word " * 400
        sids = await send_whatsapp_message("whatsapp:+1234567890", long_body)

    assert len(sids) > 1
    assert mock_client.messages.create.call_count == len(sids)


@pytest.mark.asyncio
async def test_send_raises_on_twilio_error():
    from twilio.base.exceptions import TwilioRestException

    with patch("app.services.twilio._client") as mock_client:
        mock_client.messages.create.side_effect = TwilioRestException(
            status=400, uri="/Messages", msg="Bad request"
        )
        with pytest.raises(TwilioRestException):
            await send_whatsapp_message("whatsapp:+1234567890", "Hello")


@pytest.mark.asyncio
async def test_send_error_message_swallows_exceptions():
    with patch("app.services.twilio._client") as mock_client:
        mock_client.messages.create.side_effect = Exception("Network error")
        # Must not raise
        await send_error_message("whatsapp:+1234567890")
