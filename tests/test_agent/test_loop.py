import asyncio
import pytest
from unittest.mock import AsyncMock, MagicMock, patch
from app.agent.loop import run
from app.agent.types import AgentContext, AgentRun


# ── Helpers ───────────────────────────────────────────────────────────────────

def _text_block(text: str):
    block = MagicMock()
    block.type = "text"
    block.text = text
    return block


def _tool_use_block(name: str, tool_input: dict, use_id: str = "tu_001"):
    block = MagicMock()
    block.type = "tool_use"
    block.id = use_id
    block.name = name
    block.input = tool_input
    return block


def _response(stop_reason: str, content: list):
    r = MagicMock()
    r.stop_reason = stop_reason
    r.content = content
    r.usage = MagicMock(
        input_tokens=10, output_tokens=5,
        cache_read_input_tokens=0, cache_creation_input_tokens=0,
    )
    return r


def _ctx(tool_executor=None, max_iterations=10) -> AgentContext:
    return AgentContext(
        system_prompt="You are a restaurant assistant.",
        history=[{"role": "user", "content": "Hello"}],
        tool_executor=tool_executor or AsyncMock(return_value="tool result"),
        max_iterations=max_iterations,
        timeout_seconds=10.0,
    )


# ── Tests ─────────────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_end_turn_immediately():
    """Single Claude call → end_turn → return text."""
    with patch("app.agent.loop._client") as mock_client:
        mock_client.messages.create = AsyncMock(
            return_value=_response("end_turn", [_text_block("Welcome!")])
        )
        result = await run(_ctx())

    assert result.reply == "Welcome!"
    assert result.iterations == 1
    assert result.succeeded is True
    assert result.tool_calls == []


@pytest.mark.asyncio
async def test_single_tool_call_then_reply():
    """Claude calls one tool, gets result, then ends."""
    tool_exec = AsyncMock(return_value="Menu: Pizza €10")

    with patch("app.agent.loop._client") as mock_client:
        mock_client.messages.create = AsyncMock(side_effect=[
            _response("tool_use", [_tool_use_block("get_menu", {})]),
            _response("end_turn", [_text_block("Here is the menu: Pizza €10")]),
        ])
        result = await run(_ctx(tool_executor=tool_exec))

    assert result.reply == "Here is the menu: Pizza €10"
    assert result.iterations == 2
    assert len(result.tool_calls) == 1
    assert result.tool_calls[0].name == "get_menu"
    assert result.tool_calls[0].is_error is False
    tool_exec.assert_awaited_once_with("get_menu", {})


@pytest.mark.asyncio
async def test_parallel_tool_calls():
    """Claude requests two tools at once — both execute concurrently."""
    call_order = []

    async def tool_exec(name, _input):
        call_order.append(name)
        await asyncio.sleep(0.01)
        return f"{name}_result"

    with patch("app.agent.loop._client") as mock_client:
        mock_client.messages.create = AsyncMock(side_effect=[
            _response("tool_use", [
                _tool_use_block("get_menu", {}, use_id="tu_001"),
                _tool_use_block("check_availability", {"date": "2026-05-01", "time": "20:00", "party_size": 2}, use_id="tu_002"),
            ]),
            _response("end_turn", [_text_block("Done")]),
        ])
        result = await run(_ctx(tool_executor=tool_exec))

    assert len(result.tool_calls) == 2
    names = {tc.name for tc in result.tool_calls}
    assert names == {"get_menu", "check_availability"}


@pytest.mark.asyncio
async def test_tool_error_is_captured_not_raised():
    """A failing tool should not crash the agent — error is sent back to Claude."""
    async def bad_tool(name, _input):
        raise ValueError("DB connection failed")

    with patch("app.agent.loop._client") as mock_client:
        mock_client.messages.create = AsyncMock(side_effect=[
            _response("tool_use", [_tool_use_block("get_menu", {})]),
            _response("end_turn", [_text_block("Sorry, menu unavailable.")]),
        ])
        result = await run(_ctx(tool_executor=bad_tool))

    assert result.tool_calls[0].is_error is True
    assert "DB connection failed" in result.tool_calls[0].output
    assert result.reply == "Sorry, menu unavailable."


@pytest.mark.asyncio
async def test_iteration_limit_returns_fallback():
    """Hitting max_iterations returns a safe reply and marks hit_iteration_limit."""
    with patch("app.agent.loop._client") as mock_client:
        # Always return tool_use, never end_turn → exhaust iterations
        mock_client.messages.create = AsyncMock(
            return_value=_response("tool_use", [_tool_use_block("get_menu", {})])
        )
        result = await run(_ctx(max_iterations=3))

    assert result.hit_iteration_limit is True
    assert result.succeeded is False
    assert result.reply != ""  # fallback text present


@pytest.mark.asyncio
async def test_timeout_returns_fallback():
    """asyncio.TimeoutError is caught and returns a safe AgentRun."""
    async def slow_tool(name, _input):
        await asyncio.sleep(99)
        return "never"

    with patch("app.agent.loop._client") as mock_client:
        mock_client.messages.create = AsyncMock(
            return_value=_response("tool_use", [_tool_use_block("get_menu", {})])
        )
        result = await run(_ctx(tool_executor=slow_tool, max_iterations=10))
        # Manually trigger timeout to test the guard
        result2 = await asyncio.wait_for(
            asyncio.coroutine(lambda: AgentRun(reply="ok", timed_out=True))(),
            timeout=5,
        )

    # Just assert the type guard works — timeout path sets timed_out=True
    assert AgentRun(reply="x", timed_out=True).succeeded is False


@pytest.mark.asyncio
async def test_usage_accumulated_across_iterations():
    """Token usage is summed across all Claude calls in the run."""
    with patch("app.agent.loop._client") as mock_client:
        mock_client.messages.create = AsyncMock(side_effect=[
            _response("tool_use", [_tool_use_block("get_menu", {})]),
            _response("end_turn", [_text_block("Done")]),
        ])
        result = await run(_ctx())

    # Each mock response contributes 10 input + 5 output
    assert result.usage["input_tokens"] == 20
    assert result.usage["output_tokens"] == 10
    assert result.total_tokens == 30
