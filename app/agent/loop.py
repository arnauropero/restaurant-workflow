"""
Production agent loop.

Cycle per iteration:
  1. Call Claude with current messages + tool schemas
  2. If stop_reason == end_turn  → return final text
  3. If stop_reason == tool_use  → execute all tool calls in parallel
                                 → append results → repeat
  4. Timeout or iteration cap   → return safe fallback
"""
import asyncio
import time
import structlog
import anthropic
from app.config import get_settings
from app.llm.tools import get_tool_schemas
from app.agent.types import AgentContext, AgentRun, ToolCall
from app.agent.retry import call_with_retry

settings = get_settings()
logger = structlog.get_logger()

_client = anthropic.AsyncAnthropic(api_key=settings.anthropic_api_key)

_FALLBACK_REPLY = (
    "I'm sorry, I wasn't able to complete your request right now. "
    "Please try again in a moment."
)


async def run(ctx: AgentContext) -> AgentRun:
    """
    Entry point. Wraps the inner loop in an asyncio timeout so the caller
    always gets an AgentRun — never an exception.
    """
    try:
        return await asyncio.wait_for(
            _loop(ctx),
            timeout=ctx.timeout_seconds,
        )
    except asyncio.TimeoutError:
        logger.error("agent_timeout", timeout=ctx.timeout_seconds)
        return AgentRun(reply=_FALLBACK_REPLY, timed_out=True)
    except Exception as exc:
        logger.error("agent_fatal_error", error=str(exc))
        return AgentRun(reply=_FALLBACK_REPLY)


async def _loop(ctx: AgentContext) -> AgentRun:
    tools = get_tool_schemas(ctx.enabled_tools)
    messages = list(ctx.history)
    result = AgentRun(reply=_FALLBACK_REPLY)

    for iteration in range(1, ctx.max_iterations + 1):
        result.iterations = iteration
        logger.info("agent_step", iteration=iteration, messages=len(messages))

        # ── 1. Call Claude ────────────────────────────────────────────────
        response = await call_with_retry(
            _client.messages.create,
            model=settings.claude_model,
            max_tokens=1024,
            system=[{
                "type": "text",
                "text": ctx.system_prompt,
                "cache_control": {"type": "ephemeral"},
            }],
            tools=tools,
            messages=messages,
        )

        _accumulate_usage(result.usage, response.usage)
        logger.info(
            "claude_response",
            stop_reason=response.stop_reason,
            iteration=iteration,
            input_tokens=response.usage.input_tokens,
            output_tokens=response.usage.output_tokens,
        )

        # ── 2. End turn → we're done ──────────────────────────────────────
        if response.stop_reason == "end_turn":
            result.reply = _extract_text(response) or _FALLBACK_REPLY
            return result

        # ── 3. Tool use → execute in parallel, feed results back ──────────
        if response.stop_reason == "tool_use":
            messages.append({"role": "assistant", "content": response.content})

            tool_blocks = [b for b in response.content if b.type == "tool_use"]
            tool_results, tool_records = await _execute_tools_parallel(
                tool_blocks, ctx.tool_executor
            )
            result.tool_calls.extend(tool_records)

            messages.append({"role": "user", "content": tool_results})
            continue

        # ── 4. Unexpected stop reason ─────────────────────────────────────
        logger.warning("unexpected_stop_reason", stop_reason=response.stop_reason)
        break

    logger.warning("iteration_limit_reached", limit=ctx.max_iterations)
    result.hit_iteration_limit = True
    return result


async def _execute_tools_parallel(
    tool_blocks: list,
    tool_executor,
) -> tuple[list[dict], list[ToolCall]]:
    """
    Runs all tool calls Claude requested in the same turn concurrently.
    Each tool is independent — no reason to wait for one before starting another.
    """
    async def _run_one(block) -> tuple[dict, ToolCall]:
        start = time.perf_counter()
        is_error = False
        try:
            output = await tool_executor(block.name, block.input)
            logger.info("tool_called", tool=block.name, input=block.input, output=output[:200])
        except Exception as exc:
            output = f"Error: {exc}"
            is_error = True
            logger.warning("tool_error", tool=block.name, error=str(exc))

        duration_ms = round((time.perf_counter() - start) * 1000, 2)

        api_result = {
            "type": "tool_result",
            "tool_use_id": block.id,
            "content": output,
            **({"is_error": True} if is_error else {}),
        }
        record = ToolCall(
            tool_use_id=block.id,
            name=block.name,
            input=block.input,
            output=output,
            is_error=is_error,
            duration_ms=duration_ms,
        )
        return api_result, record

    pairs = await asyncio.gather(*[_run_one(b) for b in tool_blocks])
    api_results = [p[0] for p in pairs]
    records = [p[1] for p in pairs]
    return api_results, records


def _extract_text(response) -> str:
    for block in response.content:
        if hasattr(block, "text"):
            return block.text
    return ""


def _accumulate_usage(total: dict, usage) -> None:
    total["input_tokens"] += getattr(usage, "input_tokens", 0)
    total["output_tokens"] += getattr(usage, "output_tokens", 0)
    total["cache_read_tokens"] += getattr(usage, "cache_read_input_tokens", 0)
    total["cache_write_tokens"] += getattr(usage, "cache_creation_input_tokens", 0)
