import anthropic
import structlog
from app.config import get_settings
from app.llm.tools import get_tool_schemas

settings = get_settings()
logger = structlog.get_logger()

_client = anthropic.AsyncAnthropic(api_key=settings.anthropic_api_key)


async def run_agentic_loop(
    system_prompt: str,
    history: list[dict],
    tool_executor,  # callable: (tool_name, tool_input) -> str
    enabled_tools: list[str] | None = None,
) -> tuple[str, dict]:
    """
    Runs the Claude agentic loop until end_turn or max iterations.
    Returns (final_text_response, usage_dict).
    """
    tools = get_tool_schemas(enabled_tools)
    messages = list(history)
    iterations = 0
    total_usage = {"input_tokens": 0, "output_tokens": 0, "cache_read_tokens": 0, "cache_write_tokens": 0}

    while iterations < settings.max_tool_iterations:
        iterations += 1

        response = await _client.messages.create(
            model=settings.claude_model,
            max_tokens=1024,
            system=[
                {
                    "type": "text",
                    "text": system_prompt,
                    "cache_control": {"type": "ephemeral"},  # cache system prompt
                }
            ],
            tools=tools,
            messages=messages,
        )

        _accumulate_usage(total_usage, response.usage)
        logger.debug("claude_response", stop_reason=response.stop_reason, iterations=iterations)

        if response.stop_reason == "end_turn":
            text = _extract_text(response)
            return text, total_usage

        if response.stop_reason == "tool_use":
            # Append Claude's response to history
            messages.append({"role": "assistant", "content": response.content})

            # Execute all tool calls and collect results
            tool_results = []
            for block in response.content:
                if block.type == "tool_use":
                    try:
                        result = await tool_executor(block.name, block.input)
                        tool_results.append({
                            "type": "tool_result",
                            "tool_use_id": block.id,
                            "content": str(result),
                        })
                    except Exception as exc:
                        logger.warning("tool_error", tool=block.name, error=str(exc))
                        tool_results.append({
                            "type": "tool_result",
                            "tool_use_id": block.id,
                            "content": f"Error: {exc}",
                            "is_error": True,
                        })

            messages.append({"role": "user", "content": tool_results})
            continue

        # Unexpected stop reason
        break

    logger.warning("max_iterations_reached", iterations=iterations)
    return "I'm sorry, I couldn't complete your request. Please try again.", total_usage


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
