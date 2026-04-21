import uuid
import re
from datetime import date as Date, datetime, timezone
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, and_
from app.db.models import Reservation, ReservationStatus

_TIME_RE = re.compile(r"^\d{2}:\d{2}$")

# Allowed booking window in minutes, e.g. 12:00–22:30
_OPEN_HOUR = 12
_CLOSE_HOUR = 22
_CLOSE_MINUTE = 30


def _validate_inputs(
    date: str,
    time: str,
    party_size: int,
) -> str | None:
    """Returns an error message string if validation fails, None if OK."""

    # Date format
    try:
        reservation_date = Date.fromisoformat(date)
    except ValueError:
        return f"'{date}' is not a valid date. Please use YYYY-MM-DD format."

    # Not in the past
    today = datetime.now(timezone.utc).date()
    if reservation_date < today:
        return f"Reservations cannot be made in the past. Today is {today.isoformat()}."

    # Time format
    if not _TIME_RE.match(time):
        return f"'{time}' is not a valid time. Please use HH:MM (24-hour) format."

    hour, minute = int(time[:2]), int(time[3:])

    # Business hours
    too_early = (hour, minute) < (_OPEN_HOUR, 0)
    too_late = (hour, minute) > (_CLOSE_HOUR, _CLOSE_MINUTE)
    if too_early or too_late:
        return (
            f"We only accept reservations between "
            f"{_OPEN_HOUR:02d}:00 and {_CLOSE_HOUR:02d}:{_CLOSE_MINUTE:02d}. "
            f"You requested {time}."
        )

    # Party size
    if party_size < 1:
        return "Party size must be at least 1."
    if party_size > 20:
        return "For groups larger than 20, please contact us directly."

    return None


async def create_reservation(
    db: AsyncSession,
    restaurant_id: str,
    customer_name: str,
    date: str,
    time: str,
    party_size: int,
    notes: str = "",
    customer_phone: str = "",
) -> str:
    # Input validation
    error = _validate_inputs(date, time, party_size)
    if error:
        return error

    # Duplicate check — same name + same slot (catches accidental double-booking)
    dup = await db.execute(
        select(Reservation).where(
            and_(
                Reservation.restaurant_id == restaurant_id,
                Reservation.date == date,
                Reservation.time == time,
                Reservation.customer_name == customer_name,
                Reservation.status == ReservationStatus.confirmed,
            )
        )
    )
    if dup.scalar_one_or_none():
        return (
            f"It looks like {customer_name} already has a reservation on {date} at {time}. "
            "Would you like to make a different one?"
        )

    # Capacity check — max 10 covers per time slot
    slot_query = await db.execute(
        select(Reservation).where(
            and_(
                Reservation.restaurant_id == restaurant_id,
                Reservation.date == date,
                Reservation.time == time,
                Reservation.status == ReservationStatus.confirmed,
            )
        )
    )
    booked = sum(r.party_size for r in slot_query.scalars().all())
    if booked + party_size > 10:
        remaining = max(0, 10 - booked)
        if remaining == 0:
            return f"Sorry, we're fully booked on {date} at {time}. Can I suggest a different time?"
        return (
            f"We only have {remaining} cover(s) left on {date} at {time}, "
            f"but you need {party_size}. Would another time work?"
        )

    reservation = Reservation(
        id=str(uuid.uuid4()),
        restaurant_id=restaurant_id,
        customer_name=customer_name,
        customer_phone=customer_phone or None,
        date=date,
        time=time,
        party_size=party_size,
        notes=notes or None,
        status=ReservationStatus.confirmed,
    )
    db.add(reservation)
    await db.flush()

    ref = reservation.id[:8].upper()
    return (
        f"Perfect — reservation confirmed! "
        f"Ref: {ref}. "
        f"{customer_name}, {party_size} guest(s) on {date} at {time}."
        + (f" Note: {notes}." if notes else "")
    )


async def check_availability(
    db: AsyncSession, restaurant_id: str, date: str, time: str, party_size: int
) -> str:
    error = _validate_inputs(date, time, party_size)
    if error:
        return error

    result = await db.execute(
        select(Reservation).where(
            and_(
                Reservation.restaurant_id == restaurant_id,
                Reservation.date == date,
                Reservation.time == time,
                Reservation.status == ReservationStatus.confirmed,
            )
        )
    )
    booked = sum(r.party_size for r in result.scalars().all())
    remaining = max(0, 10 - booked)

    if remaining == 0:
        return f"No availability on {date} at {time} — fully booked."
    if remaining < party_size:
        return f"Only {remaining} cover(s) available on {date} at {time}, but you need {party_size}."
    return f"Yes, we have availability on {date} at {time} — {remaining} cover(s) free."
