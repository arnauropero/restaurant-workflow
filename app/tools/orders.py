from sqlalchemy.ext.asyncio import AsyncSession


async def place_order(
    db: AsyncSession,
    restaurant_id: str,
    items: list[dict],
    customer_name: str,
    delivery_address: str = "",
) -> str:
    # TODO: persist order to DB and return order ID
    item_summary = ", ".join(f"{i['quantity']}x {i['item_name']}" for i in items)
    return f"Order placed for {customer_name}: {item_summary}."
