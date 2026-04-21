ALL_TOOLS = [
    {
        "name": "get_menu",
        "description": "Returns the current menu with items, descriptions, and prices.",
        "input_schema": {
            "type": "object",
            "properties": {
                "category": {
                    "type": "string",
                    "description": "Optional category filter (e.g. 'starters', 'mains', 'desserts').",
                }
            },
            "required": [],
        },
    },
    {
        "name": "check_availability",
        "description": "Check table availability for a given date, time, and party size.",
        "input_schema": {
            "type": "object",
            "properties": {
                "date": {"type": "string", "description": "ISO date string (YYYY-MM-DD)."},
                "time": {"type": "string", "description": "Time in HH:MM format."},
                "party_size": {"type": "integer", "description": "Number of guests."},
            },
            "required": ["date", "time", "party_size"],
        },
    },
    {
        "name": "create_reservation",
        # The description is what Claude reads to decide WHEN to call this tool.
        # Be specific: vague descriptions cause Claude to call the wrong tool or not call it at all.
        "description": (
            "Create a confirmed table reservation for a customer. "
            "Call this only after you have: customer name, date (YYYY-MM-DD), time (HH:MM), and party size. "
            "If any of those are missing, ask the customer before calling this tool."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "customer_name": {"type": "string", "description": "Full name of the customer."},
                "date": {"type": "string", "description": "Reservation date in YYYY-MM-DD format."},
                "time": {"type": "string", "description": "Reservation time in HH:MM (24h) format."},
                "party_size": {"type": "integer", "description": "Number of guests (must be > 0)."},
                "notes": {"type": "string", "description": "Special requests, allergies, or dietary requirements."},
                "customer_phone": {"type": "string", "description": "Customer's WhatsApp/phone number for the record."},
            },
            "required": ["customer_name", "date", "time", "party_size"],
        },
    },
    {
        "name": "place_order",
        "description": "Place a takeaway or delivery order for a customer.",
        "input_schema": {
            "type": "object",
            "properties": {
                "items": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {
                            "item_name": {"type": "string"},
                            "quantity": {"type": "integer"},
                        },
                        "required": ["item_name", "quantity"],
                    },
                },
                "customer_name": {"type": "string"},
                "delivery_address": {"type": "string", "description": "Required for delivery orders."},
            },
            "required": ["items", "customer_name"],
        },
    },
]

_TOOL_MAP = {t["name"]: t for t in ALL_TOOLS}


def get_tool_schemas(enabled: list[str] | None = None) -> list[dict]:
    """Return tool schemas, filtered to enabled list if provided."""
    if enabled is None:
        return ALL_TOOLS
    return [_TOOL_MAP[name] for name in enabled if name in _TOOL_MAP]
