"""
Seeds the database with a test restaurant and menu items.

Usage:
    python scripts/seed_db.py
"""
import asyncio
import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

from dotenv import load_dotenv
load_dotenv()

from app.db.session import AsyncSessionLocal, init_db
from app.db.models import Restaurant, MenuItem, Plan


async def seed():
    await init_db()

    async with AsyncSessionLocal() as db:
        # Restaurant
        restaurant = Restaurant(
            id="rest-test-001",
            name="La Trattoria",
            whatsapp_number="whatsapp:+14155238886",  # your Twilio number from .env
            plan=Plan.pro,
            system_prompt="",  # uses default waiter persona
            tool_config={"enabled_tools": ["get_menu", "check_availability", "create_reservation"]},
        )
        db.add(restaurant)

        # Menu
        items = [
            MenuItem(restaurant_id="rest-test-001", category="starters", name="Bruschetta",           description="Toasted bread, tomato, basil",    price=7.50),
            MenuItem(restaurant_id="rest-test-001", category="starters", name="Burrata",              description="Fresh burrata with olive oil",     price=11.00),
            MenuItem(restaurant_id="rest-test-001", category="mains",    name="Pasta Carbonara",      description="Egg, pecorino, guanciale",        price=14.00),
            MenuItem(restaurant_id="rest-test-001", category="mains",    name="Risotto ai Funghi",    description="Porcini mushroom risotto",        price=15.50),
            MenuItem(restaurant_id="rest-test-001", category="mains",    name="Bistecca alla Griglia",description="Grilled ribeye, rosemary butter", price=24.00),
            MenuItem(restaurant_id="rest-test-001", category="desserts", name="Tiramisu",             description="Classic recipe",                  price=6.00),
            MenuItem(restaurant_id="rest-test-001", category="desserts", name="Panna Cotta",          description="Vanilla, berry coulis",           price=6.50),
            MenuItem(restaurant_id="rest-test-001", category="drinks",   name="House Wine (glass)",   description="Red or white",                    price=5.00),
            MenuItem(restaurant_id="rest-test-001", category="drinks",   name="San Pellegrino",       description="750ml",                           price=3.50),
        ]
        for item in items:
            db.add(item)

        await db.commit()
        print("Seeded: La Trattoria + 9 menu items")


if __name__ == "__main__":
    asyncio.run(seed())
