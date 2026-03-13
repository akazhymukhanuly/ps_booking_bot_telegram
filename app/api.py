from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.db import Base, engine, get_db
from app.models import Booking, BookingStatus, Club, Payment, Product, Zone
from app.schemas import (
    AvailabilityRequest,
    AvailabilityResponse,
    BookingCreate,
    BookingListResponse,
    BookingRead,
    CatalogProductRead,
    CatalogResponse,
    SeedResponse,
    ZoneRead,
    ZonesResponse,
    PaymentMarkPaidRequest,
    ProductAdminUpdate,
    ZoneAdminUpdate,
    BookingStatusUpdate,
    ProductAdminCreate,
    ZoneAdminCreate,
)
from app.security import require_internal_api_key
from app.services_booking import build_booking_fact, build_booking_items, find_conflicting_bookings, load_booking_with_items
from app.services_pricing import DEFAULT_PRODUCTS

router = APIRouter(prefix="/api")


def booking_to_read(entity: Booking) -> BookingRead:
    return BookingRead(
        id=entity.id,
        club_id=entity.club_id,
        zone_id=entity.zone_id,
        source_channel=entity.source_channel,
        customer_name=entity.customer_name,
        customer_phone=entity.customer_phone,
        booking_date=entity.booking_date,
        start_minute=entity.start_minute,
        end_minute=entity.end_minute,
        guest_count=entity.guest_count,
        comment=entity.comment,
        status=entity.status,
        payment_status=entity.payment_status,
        payment_method=entity.payment_method,
        total_kzt=entity.total_kzt,
        items=[
            {
                "product_name_snapshot": item.product_name_snapshot,
                "category_snapshot": item.category_snapshot,
                "unit_price_kzt": item.unit_price_kzt,
                "quantity": item.quantity,
                "line_total_kzt": item.line_total_kzt,
            }
            for item in entity.items
        ],
    )


@router.on_event("startup")
async def startup() -> None:
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)


@router.get("/healthz")
async def healthz(db: AsyncSession = Depends(get_db)) -> dict[str, str]:
    await db.execute(select(1))
    return {"status": "ok"}


@router.post("/seed", response_model=SeedResponse)
async def seed(db: AsyncSession = Depends(get_db)) -> SeedResponse:
    club = (await db.execute(select(Club).limit(1))).scalar_one_or_none()
    if club is None:
        club = Club(name="MVP PS Club", city="Kyzylorda", address="Sample street 1", phone="+77770000000")
        db.add(club)
        await db.flush()

    existing_zones = (await db.execute(select(func.count(Zone.id)).where(Zone.club_id == club.id))).scalar_one()
    if existing_zones == 0:
        db.add_all(
            [
                Zone(club_id=club.id, name="PS Zone 1", capacity=4, zone_type="ps", description="Стандартная PS-зона для 2–4 гостей. Удобно для быстрых каток и обычных вечеров.", image_url="/static/generated/zone1.png"),
                Zone(club_id=club.id, name="PS Zone 2", capacity=4, zone_type="ps", description="Вторая базовая зона с таким же комфортом, подходит для парных матчей и компании друзей.", image_url="/static/generated/zone2.png"),
                Zone(club_id=club.id, name="VIP Zone", capacity=6, zone_type="vip", description="Более просторная VIP-зона для компании, длинных сессий и кальяна.", image_url="/static/generated/vip.png"),
            ]
        )

    existing_products = (await db.execute(select(func.count(Product.id)).where(Product.club_id == club.id))).scalar_one()
    if existing_products == 0:
        db.add_all([Product(club_id=club.id, **item) for item in DEFAULT_PRODUCTS])

    await db.commit()
    zone_count = (await db.execute(select(func.count(Zone.id)).where(Zone.club_id == club.id))).scalar_one()
    product_count = (await db.execute(select(func.count(Product.id)).where(Product.club_id == club.id))).scalar_one()
    return SeedResponse(club_id=club.id, zones=int(zone_count), products=int(product_count))


@router.get("/catalog", response_model=CatalogResponse)
async def catalog(club_id: int = Query(default=1), db: AsyncSession = Depends(get_db)) -> CatalogResponse:
    rows = await db.execute(select(Product).where(Product.club_id == club_id, Product.is_active.is_(True)).order_by(Product.category, Product.name))
    items = rows.scalars().all()
    return CatalogResponse(products=[CatalogProductRead(id=x.id, name=x.name, category=x.category, unit=x.unit, description=x.description, image_url=x.image_url, price_kzt=x.price_kzt) for x in items])


@router.get("/zones", response_model=ZonesResponse)
async def zones(club_id: int = Query(default=1), db: AsyncSession = Depends(get_db)) -> ZonesResponse:
    rows = await db.execute(select(Zone).where(Zone.club_id == club_id, Zone.is_active.is_(True)).order_by(Zone.id))
    items = rows.scalars().all()
    return ZonesResponse(zones=[ZoneRead(id=x.id, name=x.name, capacity=x.capacity, zone_type=x.zone_type, description=x.description, image_url=x.image_url) for x in items])


@router.post("/availability/check", response_model=AvailabilityResponse)
async def availability_check(payload: AvailabilityRequest, db: AsyncSession = Depends(get_db)) -> AvailabilityResponse:
    conflicts = await find_conflicting_bookings(db, payload)
    if conflicts:
        return AvailabilityResponse(
            available=False,
            conflicting_booking_ids=[x.id for x in conflicts],
            message="Slot is already occupied for this zone and time window.",
        )
    return AvailabilityResponse(available=True, message="Slot is available.")


async def create_booking(payload: BookingCreate, db: AsyncSession, force_manual: bool = False) -> BookingRead:
    conflicts = await find_conflicting_bookings(db, payload)
    if conflicts:
        raise HTTPException(status_code=409, detail={
            "message": "Booking conflict: zone already reserved for overlapping time.",
            "conflicting_booking_ids": [x.id for x in conflicts],
        })

    entity = Booking(
        club_id=payload.club_id,
        zone_id=payload.zone_id,
        source_channel=("manual" if force_manual else payload.source_channel.value),
        customer_name=payload.customer_name,
        customer_phone=payload.customer_phone,
        booking_date=payload.booking_date,
        start_minute=payload.start_minute,
        end_minute=payload.end_minute,
        guest_count=payload.guest_count,
        comment=payload.comment,
        status=BookingStatus.PENDING.value,
        payment_status="pending",
        payment_method="kaspi_manual",
        total_kzt=0,
    )
    db.add(entity)
    await db.flush()

    items, menu_total = await build_booking_items(db, entity, payload)
    zone_product = await db.execute(select(Product).where(Product.club_id == payload.club_id, Product.name == "PlayStation 1 hour"))
    ps_hour = zone_product.scalar_one_or_none()
    duration_hours = max(1, round((payload.end_minute - payload.start_minute) / 60))
    gaming_total = (ps_hour.price_kzt if ps_hour else 3500) * duration_hours
    total_kzt = gaming_total + menu_total
    entity.total_kzt = total_kzt
    db.add_all(items)
    db.add(build_booking_fact(entity, items, total_kzt))
    db.add(Payment(booking=entity, amount_kzt=total_kzt, method="kaspi_manual", status="pending"))
    await db.commit()

    booking = await load_booking_with_items(db, entity.id)
    if booking is None:
        raise HTTPException(status_code=500, detail="Booking created but could not be reloaded")
    return booking_to_read(booking)


@router.post("/bookings/public", response_model=BookingRead)
async def create_public_booking(payload: BookingCreate, db: AsyncSession = Depends(get_db)) -> BookingRead:
    return await create_booking(payload, db)


@router.post("/bookings/manual", response_model=BookingRead, dependencies=[Depends(require_internal_api_key)])
async def create_manual_booking(payload: BookingCreate, db: AsyncSession = Depends(get_db)) -> BookingRead:
    return await create_booking(payload, db, force_manual=True)


@router.post("/products", dependencies=[Depends(require_internal_api_key)])
async def create_product(payload: ProductAdminCreate, db: AsyncSession = Depends(get_db)) -> dict:
    product = Product(
        club_id=payload.club_id,
        name=payload.name,
        category=payload.category,
        unit=payload.unit,
        description=payload.description,
        image_url=payload.image_url,
        price_kzt=payload.price_kzt,
        is_active=True,
    )
    db.add(product)
    await db.commit()
    await db.refresh(product)
    return {"status": "ok", "product_id": product.id}


@router.patch("/products/{product_id}", dependencies=[Depends(require_internal_api_key)])
async def update_product(product_id: int, payload: ProductAdminUpdate, db: AsyncSession = Depends(get_db)) -> dict:
    product = await db.get(Product, product_id)
    if product is None:
        raise HTTPException(status_code=404, detail="Product not found")
    for field in ["name", "description", "image_url", "price_kzt", "is_active"]:
        value = getattr(payload, field)
        if value is not None:
            setattr(product, field, value)
    await db.commit()
    return {"status": "ok", "product_id": product_id}


@router.post("/zones", dependencies=[Depends(require_internal_api_key)])
async def create_zone(payload: ZoneAdminCreate, db: AsyncSession = Depends(get_db)) -> dict:
    zone = Zone(
        club_id=payload.club_id,
        name=payload.name,
        zone_type=payload.zone_type,
        description=payload.description,
        image_url=payload.image_url,
        capacity=payload.capacity,
        is_active=True,
    )
    db.add(zone)
    await db.commit()
    await db.refresh(zone)
    return {"status": "ok", "zone_id": zone.id}


@router.patch("/zones/{zone_id}", dependencies=[Depends(require_internal_api_key)])
async def update_zone(zone_id: int, payload: ZoneAdminUpdate, db: AsyncSession = Depends(get_db)) -> dict:
    zone = await db.get(Zone, zone_id)
    if zone is None:
        raise HTTPException(status_code=404, detail="Zone not found")
    for field in ["name", "description", "image_url", "capacity", "is_active"]:
        value = getattr(payload, field)
        if value is not None:
            setattr(zone, field, value)
    await db.commit()
    return {"status": "ok", "zone_id": zone_id}


@router.post("/bookings/{booking_id}/mark-paid")
async def mark_booking_paid(
    booking_id: int,
    payload: PaymentMarkPaidRequest,
    db: AsyncSession = Depends(get_db),
) -> dict:
    booking = await db.get(Booking, booking_id)
    if booking is None:
        raise HTTPException(status_code=404, detail="Booking not found")
    booking.payment_status = "paid_check_sent"
    payment_row = (await db.execute(select(Payment).where(Payment.booking_id == booking_id).order_by(Payment.id.desc()))).scalars().first()
    if payment_row:
        payment_row.status = "paid_check_sent"
        if payload.receipt_file_id:
            payment_row.receipt_file_id = payload.receipt_file_id
    await db.commit()
    return {"status": "ok", "booking_id": booking_id, "payment_status": booking.payment_status}


@router.patch("/bookings/{booking_id}/status", dependencies=[Depends(require_internal_api_key)])
async def update_booking_status(booking_id: int, payload: BookingStatusUpdate, db: AsyncSession = Depends(get_db)) -> dict:
    booking = await db.get(Booking, booking_id)
    if booking is None:
        raise HTTPException(status_code=404, detail="Booking not found")
    booking.status = payload.status
    if payload.payment_status is not None:
        booking.payment_status = payload.payment_status
    await db.commit()
    return {"status": "ok", "booking_id": booking_id, "booking_status": booking.status, "payment_status": booking.payment_status}


@router.get("/bookings", response_model=BookingListResponse, dependencies=[Depends(require_internal_api_key)])
async def list_bookings(
    club_id: int = Query(default=1),
    status: str | None = Query(default=None),
    db: AsyncSession = Depends(get_db),
) -> BookingListResponse:
    query = select(Booking).options(selectinload(Booking.items)).where(Booking.club_id == club_id)
    if status:
        query = query.where(Booking.status == status)
    query = query.order_by(Booking.booking_date.desc(), Booking.start_minute.desc())
    rows = await db.execute(query)
    items = rows.scalars().all()
    return BookingListResponse(items=[booking_to_read(x) for x in items], total=len(items))
