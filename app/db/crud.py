from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from app.db.models import Restaurant, Conversation, ProcessedMessage, CostRecord
from datetime import datetime, timezone


async def get_restaurant_by_number(db: AsyncSession, number: str) -> Restaurant | None:
    result = await db.execute(
        select(Restaurant).where(Restaurant.whatsapp_number == number, Restaurant.is_active == True)
    )
    return result.scalar_one_or_none()


async def get_or_create_conversation(
    db: AsyncSession, restaurant_id: str, sender_number: str
) -> Conversation:
    result = await db.execute(
        select(Conversation).where(
            Conversation.restaurant_id == restaurant_id,
            Conversation.sender_number == sender_number,
        )
    )
    conv = result.scalar_one_or_none()
    if not conv:
        conv = Conversation(restaurant_id=restaurant_id, sender_number=sender_number)
        db.add(conv)
        await db.flush()
    return conv


async def save_conversation(db: AsyncSession, conv: Conversation) -> None:
    conv.last_active = datetime.now(timezone.utc)
    await db.commit()


async def is_message_processed(db: AsyncSession, message_sid: str) -> bool:
    result = await db.execute(
        select(ProcessedMessage).where(ProcessedMessage.message_sid == message_sid)
    )
    return result.scalar_one_or_none() is not None


async def mark_message_processed(db: AsyncSession, message_sid: str) -> None:
    db.add(ProcessedMessage(message_sid=message_sid))
    await db.commit()


async def record_cost(
    db: AsyncSession,
    restaurant_id: str,
    input_tokens: int,
    output_tokens: int,
    cache_read_tokens: int = 0,
    cache_write_tokens: int = 0,
) -> None:
    db.add(CostRecord(
        restaurant_id=restaurant_id,
        input_tokens=input_tokens,
        output_tokens=output_tokens,
        cache_read_tokens=cache_read_tokens,
        cache_write_tokens=cache_write_tokens,
    ))
    await db.commit()
