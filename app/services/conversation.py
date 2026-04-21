import anthropic
import structlog
from sqlalchemy.ext.asyncio import AsyncSession
from app.config import get_settings
from app.db.models import Conversation
from app.llm.prompts import SUMMARY_PROMPT

settings = get_settings()
logger = structlog.get_logger()

_client = anthropic.AsyncAnthropic(api_key=settings.anthropic_api_key)


def append_user_message(conv: Conversation, text: str) -> None:
    conv.history = conv.history + [{"role": "user", "content": text}]
    conv.turn_count += 1


def append_assistant_message(conv: Conversation, text: str) -> None:
    conv.history = conv.history + [{"role": "assistant", "content": text}]


def get_messages_for_claude(conv: Conversation) -> list[dict]:
    """Return history windowed to max_history_turns, prepending summary if present."""
    history = conv.history[-settings.max_history_turns * 2:]  # *2 = user+assistant pairs
    if conv.summary and len(conv.history) > settings.max_history_turns * 2:
        summary_injection = [{
            "role": "user",
            "content": f"[Conversation summary so far]: {conv.summary}",
        }, {
            "role": "assistant",
            "content": "Understood. I'll keep that context in mind.",
        }]
        return summary_injection + history
    return history


async def maybe_summarize(conv: Conversation) -> None:
    """Summarize and trim history when it exceeds the threshold."""
    if conv.turn_count < settings.summary_threshold_turns:
        return

    logger.info("summarizing_conversation", turns=conv.turn_count)
    history_text = "\n".join(
        f"{m['role'].upper()}: {m['content']}"
        for m in conv.history
        if isinstance(m.get("content"), str)
    )

    response = await _client.messages.create(
        model=settings.claude_model,
        max_tokens=512,
        messages=[{
            "role": "user",
            "content": SUMMARY_PROMPT.format(history=history_text),
        }],
    )

    conv.summary = response.content[0].text
    conv.history = conv.history[-settings.max_history_turns:]  # keep recent turns only
    conv.turn_count = settings.max_history_turns
