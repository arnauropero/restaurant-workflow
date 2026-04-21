import pytest
from unittest.mock import AsyncMock, MagicMock
from app.tools.menu import get_menu

RESTAURANT_ID = "rest-001"


def _mock_db(items: list):
    db = AsyncMock()
    result = MagicMock()
    result.scalars.return_value.all.return_value = items
    db.execute = AsyncMock(return_value=result)
    return db


def _item(name, category, price, description=""):
    m = MagicMock()
    m.name = name
    m.category = category
    m.price = price
    m.description = description
    m.is_available = True
    return m


@pytest.mark.asyncio
async def test_get_menu_returns_formatted_output():
    db = _mock_db([
        _item("Bruschetta", "starters", 7.50, "Toasted bread with tomato"),
        _item("Pasta Carbonara", "mains", 14.00),
    ])
    result = await get_menu(db, RESTAURANT_ID)
    assert "STARTERS" in result
    assert "Bruschetta" in result
    assert "€7.50" in result
    assert "MAINS" in result


@pytest.mark.asyncio
async def test_get_menu_empty():
    db = _mock_db([])
    result = await get_menu(db, RESTAURANT_ID)
    assert "no menu items" in result.lower()


@pytest.mark.asyncio
async def test_get_menu_category_filter():
    db = _mock_db([_item("Tiramisu", "desserts", 6.00)])
    result = await get_menu(db, RESTAURANT_ID, category="desserts")
    assert "Tiramisu" in result
    assert "€6.00" in result
