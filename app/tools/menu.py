from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, and_
from app.db.models import MenuItem


async def get_menu(
    db: AsyncSession, restaurant_id: str, category: str | None = None
) -> str:
    conditions = [
        MenuItem.restaurant_id == restaurant_id,
        MenuItem.is_available == True,
    ]
    if category:
        conditions.append(MenuItem.category == category.lower())

    result = await db.execute(
        select(MenuItem).where(and_(*conditions)).order_by(MenuItem.category, MenuItem.name)
    )
    items = result.scalars().all()

    if not items:
        return "No menu items found" + (f" in category '{category}'" if category else "") + "."

    # Group by category for readable output
    grouped: dict[str, list[MenuItem]] = {}
    for item in items:
        grouped.setdefault(item.category, []).append(item)

    lines = []
    for cat, cat_items in grouped.items():
        lines.append(f"\n{cat.upper()}")
        for item in cat_items:
            desc = f" — {item.description}" if item.description else ""
            lines.append(f"  • {item.name}{desc} (€{item.price:.2f})")

    return "\n".join(lines).strip()
