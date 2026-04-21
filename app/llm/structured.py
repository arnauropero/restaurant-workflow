"""
Structured output from Claude using tool use.

Forcing Claude to call a single tool is the most reliable way to get
valid JSON — Claude cannot return plain text when a tool_choice is set.
"""
import json
import structlog
from enum import Enum
from pydantic import BaseModel, ValidationError
from anthropic import AsyncAnthropic
from app.config import get_settings

settings = get_settings()
logger = structlog.get_logger()
_client = AsyncAnthropic(api_key=settings.anthropic_api_key)


# ---------------------------------------------------------------------------
# Output schema
# ---------------------------------------------------------------------------

class ActionType(str, Enum):
    reserve = "reserve"
    reply = "reply"
    clarify = "clarify"


class ReservationDetails(BaseModel):
    customer_name: str | None = None
    date: str | None = None          # ISO format: YYYY-MM-DD
    time: str | None = None          # HH:MM
    party_size: int | None = None
    notes: str | None = None


class StructuredResponse(BaseModel):
    action: ActionType
    reply_text: str                  # always present — what to send to the user
    reservation: ReservationDetails | None = None
    confidence: float = 1.0          # 0.0–1.0, how confident Claude is in the intent


# ---------------------------------------------------------------------------
# Tool definition — the schema Claude must fill
# ---------------------------------------------------------------------------

_RESPONSE_TOOL = {
    "name": "respond",
    "description": (
        "Always call this tool to produce your response. "
        "Set action='reserve' if the user wants to make a reservation, "
        "'reply' for general questions or information, "
        "'clarify' if you need more information before acting."
    ),
    "input_schema": {
        "type": "object",
        "properties": {
            "action": {
                "type": "string",
                "enum": ["reserve", "reply", "clarify"],
                "description": "The type of action to take.",
            },
            "reply_text": {
                "type": "string",
                "description": "The message to send back to the user.",
            },
            "reservation": {
                "type": "object",
                "description": "Required when action is 'reserve'. Fill as many fields as the user provided.",
                "properties": {
                    "customer_name": {"type": "string"},
                    "date": {"type": "string", "description": "YYYY-MM-DD"},
                    "time": {"type": "string", "description": "HH:MM"},
                    "party_size": {"type": "integer"},
                    "notes": {"type": "string"},
                },
            },
            "confidence": {
                "type": "number",
                "description": "Your confidence in the detected intent, between 0.0 and 1.0.",
            },
        },
        "required": ["action", "reply_text"],
    },
}

_SYSTEM_PROMPT = """You are a restaurant assistant. Your job is to understand what the customer wants
and always respond by calling the 'respond' tool with a structured action.

Rules:
- If the customer mentions booking, reservation, table, or a specific date/time → action: reserve
- If any reservation fields are missing → action: clarify, ask only for the missing fields
- For everything else (menu questions, hours, etc.) → action: reply
- Always set reply_text to a natural, friendly message the customer will read
- Set confidence based on how clear the intent is (1.0 = crystal clear, 0.5 = ambiguous)"""


# ---------------------------------------------------------------------------
# Main function
# ---------------------------------------------------------------------------

async def detect_and_respond(
    user_message: str,
    history: list[dict] | None = None,
    max_retries: int = 2,
) -> StructuredResponse:
    """
    Calls Claude with tool_choice={"type": "tool", "name": "respond"} to force
    a structured JSON response. Retries on validation failure.
    """
    messages = list(history or []) + [{"role": "user", "content": user_message}]

    for attempt in range(max_retries + 1):
        try:
            response = await _client.messages.create(
                model=settings.claude_model,
                max_tokens=512,
                system=_SYSTEM_PROMPT,
                tools=[_RESPONSE_TOOL],
                # Force Claude to call exactly this tool — no plain text escape hatch
                tool_choice={"type": "tool", "name": "respond"},
                messages=messages,
            )

            tool_block = next(
                (b for b in response.content if b.type == "tool_use"),
                None,
            )

            if tool_block is None:
                raise ValueError("Claude returned no tool_use block")

            return StructuredResponse.model_validate(tool_block.input)

        except ValidationError as exc:
            logger.warning("structured_output_validation_failed", attempt=attempt, error=str(exc))
            if attempt == max_retries:
                return _fallback_response(user_message)

            # Feed the error back to Claude so it can self-correct
            messages = messages + [
                {"role": "assistant", "content": response.content},
                {
                    "role": "user",
                    "content": (
                        f"Your previous response failed validation: {exc.errors()}. "
                        "Please call the 'respond' tool again with valid data."
                    ),
                },
            ]

        except Exception as exc:
            logger.error("structured_output_error", attempt=attempt, error=str(exc))
            if attempt == max_retries:
                return _fallback_response(user_message)


def _fallback_response(user_message: str) -> StructuredResponse:
    """Safe fallback when all retries are exhausted."""
    logger.error("structured_output_fallback_triggered", message=user_message)
    return StructuredResponse(
        action=ActionType.reply,
        reply_text="I'm sorry, I had trouble understanding your request. Could you rephrase it?",
        confidence=0.0,
    )


# ---------------------------------------------------------------------------
# JSON repair utility — for edge cases where raw JSON is used elsewhere
# ---------------------------------------------------------------------------

def safe_parse_json(raw: str) -> dict | None:
    """
    Attempts to extract and parse JSON from a raw string.
    Handles Claude wrapping JSON in markdown code fences.
    """
    raw = raw.strip()

    # Strip markdown code fences if present
    if raw.startswith("```"):
        lines = raw.splitlines()
        raw = "\n".join(lines[1:-1] if lines[-1].strip() == "```" else lines[1:])

    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        # Last resort: find the first { ... } block
        start = raw.find("{")
        end = raw.rfind("}")
        if start != -1 and end != -1 and end > start:
            try:
                return json.loads(raw[start : end + 1])
            except json.JSONDecodeError:
                pass

    logger.warning("json_repair_failed", raw=raw[:200])
    return None
