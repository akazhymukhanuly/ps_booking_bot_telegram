from sqlalchemy import and_, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models import Booking, BookingFact, BookingItem, BookingStatus, Product
from app.schemas import AvailabilityRequest, BookingCreate
from app.services_pricing import minutes_to_hours

ACTIVE_CONFLICT_STATUSES = [
    BookingStatus.PENDING.value,
    BookingStatus.CONFIRMED.value,
    BookingStatus.SEATED.value,
]


async def find_conflicting_bookings(db: AsyncSession, payload: AvailabilityRequest | BookingCreate) -> list[Booking]:
    query = (
        select(Booking)
        .where(Booking.club_id == payload.club_id)
        .where(Booking.zone_id == payload.zone_id)
        .where(Booking.booking_date == payload.booking_date)
        .where(Booking.status.in_(ACTIVE_CONFLICT_STATUSES))
        .where(
            and_(
                Booking.start_minute < payload.end_minute,
                Booking.end_minute > payload.start_minute,
            )
        )
    )
    rows = await db.execute(query)
    return list(rows.scalars().all())


async def build_booking_items(db: AsyncSession, booking: Booking, payload: BookingCreate) -> tuple[list[BookingItem], int]:
    total = 0
    items: list[BookingItem] = []
    for raw in payload.items:
        product = await db.get(Product, raw.product_id)
        if product is None or not product.is_active:
            continue
        line_total = product.price_kzt * raw.quantity
        total += line_total
        items.append(
            BookingItem(
                booking=booking,
                product_id=product.id,
                product_name_snapshot=product.name,
                category_snapshot=product.category,
                unit_price_kzt=product.price_kzt,
                quantity=raw.quantity,
                line_total_kzt=line_total,
            )
        )
    return items, total


def build_booking_fact(booking: Booking, items: list[BookingItem], total_kzt: int) -> BookingFact:
    gaming_hours_total = minutes_to_hours(booking.start_minute, booking.end_minute)
    hookah_count = sum(x.quantity for x in items if x.category_snapshot == "hookah")
    drink_items_count = sum(x.quantity for x in items if x.category_snapshot == "drink")
    food_items_count = sum(x.quantity for x in items if x.category_snapshot == "food")
    combo_items_count = sum(x.quantity for x in items if x.category_snapshot == "combo")
    return BookingFact(
        booking=booking,
        fact_date=booking.booking_date,
        guest_count=booking.guest_count,
        total_kzt=total_kzt,
        gaming_hours_total=gaming_hours_total,
        hookah_count=hookah_count,
        drink_items_count=drink_items_count,
        food_items_count=food_items_count,
        combo_items_count=combo_items_count,
    )


async def load_booking_with_items(db: AsyncSession, booking_id: int) -> Booking | None:
    query = select(Booking).options(selectinload(Booking.items)).where(Booking.id == booking_id)
    result = await db.execute(query)
    return result.scalar_one_or_none()
