import pytest
from unittest.mock import AsyncMock, MagicMock, patch
from app.llm.structured import detect_and_respond, safe_parse_json, ActionType, StructuredResponse


def _make_tool_response(action, reply_text, reservation=None, confidence=1.0):
    block = MagicMock()
    block.type = "tool_use"
    block.input = {
        "action": action,
        "reply_text": reply_text,
        "confidence": confidence,
        **({"reservation": reservation} if reservation else {}),
    }
    response = MagicMock()
    response.content = [block]
    return response


@pytest.mark.asyncio
async def test_detects_reservation_intent():
    mock_response = _make_tool_response(
        action="reserve",
        reply_text="I'll book a table for 2 on Friday at 8pm. May I have your name?",
        reservation={"date": "2026-04-24", "time": "20:00", "party_size": 2},
        confidence=0.95,
    )

    with patch("app.llm.structured._client") as mock_client:
        mock_client.messages.create = AsyncMock(return_value=mock_response)
        result = await detect_and_respond("I'd like a table for 2 on Friday at 8pm")

    assert result.action == ActionType.reserve
    assert result.reservation.party_size == 2
    assert result.reservation.date == "2026-04-24"
    assert result.confidence >= 0.9


@pytest.mark.asyncio
async def test_detects_reply_intent():
    mock_response = _make_tool_response(
        action="reply",
        reply_text="We're open Monday to Sunday, 12pm to 11pm.",
    )

    with patch("app.llm.structured._client") as mock_client:
        mock_client.messages.create = AsyncMock(return_value=mock_response)
        result = await detect_and_respond("What are your opening hours?")

    assert result.action == ActionType.reply
    assert result.reservation is None


@pytest.mark.asyncio
async def test_fallback_on_repeated_failure():
    """When all retries fail, must return a safe fallback — never raise."""
    with patch("app.llm.structured._client") as mock_client:
        mock_client.messages.create = AsyncMock(side_effect=Exception("API down"))
        result = await detect_and_respond("Book me a table")

    assert isinstance(result, StructuredResponse)
    assert result.action == ActionType.reply
    assert result.confidence == 0.0


# --- safe_parse_json ---

def test_parses_clean_json():
    raw = '{"action": "reply", "reply_text": "Hello"}'
    assert safe_parse_json(raw) == {"action": "reply", "reply_text": "Hello"}


def test_strips_markdown_fences():
    raw = '```json\n{"action": "reply", "reply_text": "Hello"}\n```'
    assert safe_parse_json(raw)["action"] == "reply"


def test_extracts_json_from_prose():
    raw = 'Sure, here is the JSON: {"action": "reserve"} — let me know!'
    assert safe_parse_json(raw) == {"action": "reserve"}


def test_returns_none_on_garbage():
    assert safe_parse_json("this is not json at all") is None
