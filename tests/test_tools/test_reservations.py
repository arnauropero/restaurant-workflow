import pytest
from unittest.mock import AsyncMock, MagicMock
from app.tools.reservations import create_reservation, check_availability, _validate_inputs
from app.db.models import ReservationStatus

RESTAURANT_ID = "rest-001"
FUTURE_DATE = "2099-12-31"   # always in the future
VALID_TIME = "20:00"


def _mock_db(existing_reservations: list | None = None):
    db = AsyncMock()
    rows = existing_reservations or []

    # First execute call = duplicate check (returns None), second = capacity check
    dup_result = MagicMock()
    dup_result.scalar_one_or_none.return_value = None

    cap_result = MagicMock()
    cap_result.scalars.return_value.all.return_value = rows

    db.execute = AsyncMock(side_effect=[dup_result, cap_result])
    db.add = MagicMock()
    db.flush = AsyncMock()
    return db


def _reservation(party_size: int):
    r = MagicMock()
    r.party_size = party_size
    r.status = ReservationStatus.confirmed
    return r


# ── _validate_inputs ─────────────────────────────────────────────────────────

def test_valid_inputs():
    assert _validate_inputs(FUTURE_DATE, VALID_TIME, 4) is None


def test_invalid_date_format():
    assert _validate_inputs("31/12/2099", VALID_TIME, 2) is not None


def test_past_date():
    assert _validate_inputs("2000-01-01", VALID_TIME, 2) is not None


def test_invalid_time_format():
    assert _validate_inputs(FUTURE_DATE, "8pm", 2) is not None


def test_before_opening_time():
    assert _validate_inputs(FUTURE_DATE, "10:00", 2) is not None


def test_after_closing_time():
    assert _validate_inputs(FUTURE_DATE, "23:00", 2) is not None


def test_zero_party_size():
    assert _validate_inputs(FUTURE_DATE, VALID_TIME, 0) is not None


def test_party_size_over_limit():
    assert _validate_inputs(FUTURE_DATE, VALID_TIME, 21) is not None


# ── create_reservation ────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_create_reservation_success():
    db = _mock_db()
    result = await create_reservation(
        db, RESTAURANT_ID, customer_name="Maria", date=FUTURE_DATE, time=VALID_TIME, party_size=3
    )
    assert "confirmed" in result.lower()
    assert "Maria" in result
    db.add.assert_called_once()


@pytest.mark.asyncio
async def test_create_reservation_fully_booked():
    db = _mock_db([_reservation(10)])
    result = await create_reservation(
        db, RESTAURANT_ID, customer_name="John", date=FUTURE_DATE, time=VALID_TIME, party_size=2
    )
    assert "fully booked" in result.lower()
    db.add.assert_not_called()


@pytest.mark.asyncio
async def test_create_reservation_invalid_date_rejected():
    db = _mock_db()
    result = await create_reservation(
        db, RESTAURANT_ID, customer_name="Ana", date="2000-01-01", time=VALID_TIME, party_size=2
    )
    assert "past" in result.lower()
    db.add.assert_not_called()


@pytest.mark.asyncio
async def test_create_reservation_outside_hours_rejected():
    db = _mock_db()
    result = await create_reservation(
        db, RESTAURANT_ID, customer_name="Ana", date=FUTURE_DATE, time="23:00", party_size=2
    )
    assert "23:00" in result
    db.add.assert_not_called()


# ── check_availability ────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_check_availability_free():
    db = AsyncMock()
    result_mock = MagicMock()
    result_mock.scalars.return_value.all.return_value = [_reservation(3)]
    db.execute = AsyncMock(return_value=result_mock)

    result = await check_availability(db, RESTAURANT_ID, FUTURE_DATE, VALID_TIME, 2)
    assert "available" in result.lower()


@pytest.mark.asyncio
async def test_check_availability_full():
    db = AsyncMock()
    result_mock = MagicMock()
    result_mock.scalars.return_value.all.return_value = [_reservation(10)]
    db.execute = AsyncMock(return_value=result_mock)

    result = await check_availability(db, RESTAURANT_ID, FUTURE_DATE, VALID_TIME, 2)
    assert "fully booked" in result.lower()


@pytest.mark.asyncio
async def test_check_availability_invalid_time_rejected():
    db = AsyncMock()
    result = await check_availability(db, RESTAURANT_ID, FUTURE_DATE, "07:00", 2)
    assert "07:00" in result
    db.execute.assert_not_called()
