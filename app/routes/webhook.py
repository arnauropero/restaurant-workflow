import structlog
from fastapi import APIRouter, Depends, Form, BackgroundTasks, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from app.db.session import get_db
from app.db import crud
from app.services import conversation as conv_service
from app.services.twilio import send_whatsapp_message, send_error_message
from app.agent import loop as agent
from app.agent.types import AgentContext
from app.llm.prompts import build_system_prompt
from app.tools.executor import execute_tool
from app.config import get_settings

router = APIRouter()
logger = structlog.get_logger()
settings = get_settings()


@router.post("/webhook")
async def webhook(
    background_tasks: BackgroundTasks,
    From: str = Form(...),
    To: str = Form(...),
    Body: str = Form(default=""),      # empty string on media-only messages
    MessageSid: str = Form(...),
    NumMedia: int = Form(default=0),   # number of attached media files
    db: AsyncSession = Depends(get_db),
):
    # Idempotency — Twilio retries on timeout; skip already-processed messages
    if await crud.is_message_processed(db, MessageSid):
        logger.info("duplicate_message_skipped", sid=MessageSid)
        return {"status": "duplicate"}
    await crud.mark_message_processed(db, MessageSid)

    restaurant = await crud.get_restaurant_by_number(db, To)
    if not restaurant:
        logger.warning("unknown_restaurant_number", number=To)
        raise HTTPException(status_code=404, detail="Restaurant not found")

    # Normalise the user message: media-only messages have an empty Body
    user_text = Body.strip()
    if not user_text:
        if NumMedia > 0:
            user_text = "[Customer sent a media file]"
        else:
            # Empty message with no media — nothing to process
            return {"status": "ignored"}

    with structlog.contextvars.bound_contextvars(
        restaurant_id=restaurant.id,
        sender=From,
        message_sid=MessageSid,
    ):
        background_tasks.add_task(
            _process_message,
            restaurant_id=restaurant.id,
            restaurant_name=restaurant.name,
            system_prompt_override=restaurant.system_prompt,
            enabled_tools=list(restaurant.tool_config.get("enabled_tools", [])) or None,
            sender=From,
            body=user_text,
        )

    # Return 200 immediately — Twilio requires a response within 15s
    return {"status": "accepted"}


async def _process_message(
    restaurant_id: str,
    restaurant_name: str,
    system_prompt_override: str | None,
    enabled_tools: list[str] | None,
    sender: str,
    body: str,
) -> None:
    from app.db.session import AsyncSessionLocal

    async with AsyncSessionLocal() as db:
        try:
            conv = await crud.get_or_create_conversation(db, restaurant_id, sender)
            conv_service.append_user_message(conv, body)
            await conv_service.maybe_summarize(conv)

            async def tool_executor(tool_name: str, tool_input: dict) -> str:
                return await execute_tool(tool_name, tool_input, db, restaurant_id)

            ctx = AgentContext(
                system_prompt=build_system_prompt(restaurant_name, system_prompt_override or ""),
                history=conv_service.get_messages_for_claude(conv),
                tool_executor=tool_executor,
                enabled_tools=enabled_tools,
                max_iterations=settings.max_tool_iterations,
                timeout_seconds=55.0,
            )

            run = await agent.run(ctx)

            logger.info(
                "agent_run_complete",
                succeeded=run.succeeded,
                iterations=run.iterations,
                tool_calls=[
                    {"tool": tc.name, "ok": not tc.is_error, "ms": tc.duration_ms}
                    for tc in run.tool_calls
                ],
                total_tokens=run.total_tokens,
                timed_out=run.timed_out,
                hit_limit=run.hit_iteration_limit,
            )

            conv_service.append_assistant_message(conv, run.reply)
            await crud.save_conversation(db, conv)
            await crud.record_cost(db, restaurant_id, **run.usage)

            await send_whatsapp_message(to=sender, body=run.reply)

        except Exception as exc:
            # The background task cannot surface errors to the HTTP response.
            # Log the full exception and send the user a safe fallback message.
            logger.error("process_message_failed", sender=sender, error=str(exc), exc_info=True)
            await send_error_message(to=sender)
