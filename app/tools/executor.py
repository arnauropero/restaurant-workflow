from sqlalchemy.ext.asyncio import AsyncSession
from app.tools import menu, reservations, orders


async def execute_tool(
    tool_name: str,
    tool_input: dict,
    db: AsyncSession,
    restaurant_id: str,
) -> str:
    """Dispatch Claude tool calls to their implementations."""
    match tool_name:
        case "get_menu":
            return await menu.get_menu(db, restaurant_id, **tool_input)
        case "check_availability":
            return await reservations.check_availability(db, restaurant_id, **tool_input)
        case "create_reservation":
            return await reservations.create_reservation(db, restaurant_id, **tool_input)
        case "place_order":
            return await orders.place_order(db, restaurant_id, **tool_input)
        case _:
            raise ValueError(f"Unknown tool: {tool_name}")
