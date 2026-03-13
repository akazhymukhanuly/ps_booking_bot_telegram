from datetime import date
from enum import StrEnum

from pydantic import BaseModel, Field, field_validator


class BookingChannel(StrEnum):
    BOT = "bot"
    WHATSAPP = "whatsapp"
    INSTAGRAM = "instagram"
    MANUAL = "manual"


class BookingStatus(StrEnum):
    PENDING = "pending"
    CONFIRMED = "confirmed"
    SEATED = "seated"
    CANCELLED = "cancelled"
    COMPLETED = "completed"


class CatalogProductRead(BaseModel):
    id: int
    name: str
    category: str
    unit: str
    description: str = ""
    image_url: str = ""
    price_kzt: int


class ZoneRead(BaseModel):
    id: int
    name: str
    capacity: int
    zone_type: str
    description: str = ""
    image_url: str = ""


class BookingItemCreate(BaseModel):
    product_id: int
    quantity: int = Field(gt=0, le=100, default=1)


class AvailabilityRequest(BaseModel):
    club_id: int = 1
    zone_id: int
    booking_date: date
    start_minute: int = Field(ge=0, lt=1440)
    end_minute: int = Field(gt=0, le=1440)

    @field_validator("end_minute")
    @classmethod
    def validate_window(cls, value: int, info):
        start = info.data.get("start_minute", 0)
        if value <= start:
            raise ValueError("end_minute must be greater than start_minute")
        return value


class BookingCreate(BaseModel):
    club_id: int = 1
    zone_id: int
    source_channel: BookingChannel = BookingChannel.BOT
    customer_name: str = Field(min_length=2, max_length=128)
    customer_phone: str = Field(min_length=5, max_length=64)
    booking_date: date
    start_minute: int = Field(ge=0, lt=1440)
    end_minute: int = Field(gt=0, le=1440)
    guest_count: int = Field(gt=0, le=50)
    comment: str = Field(default="", max_length=1000)
    items: list[BookingItemCreate] = Field(default_factory=list)

    @field_validator("customer_phone")
    @classmethod
    def validate_phone(cls, value: str) -> str:
        digits = sum(ch.isdigit() for ch in value)
        if digits < 10:
            raise ValueError("Phone must include at least 10 digits")
        return value.strip()

    @field_validator("end_minute")
    @classmethod
    def validate_booking_window(cls, value: int, info):
        start = info.data.get("start_minute", 0)
        if value <= start:
            raise ValueError("end_minute must be greater than start_minute")
        return value


class BookingItemRead(BaseModel):
    product_name_snapshot: str
    category_snapshot: str
    unit_price_kzt: int
    quantity: int
    line_total_kzt: int


class BookingRead(BaseModel):
    id: int
    club_id: int
    zone_id: int
    source_channel: str
    customer_name: str
    customer_phone: str
    booking_date: date
    start_minute: int
    end_minute: int
    guest_count: int
    comment: str
    status: str
    payment_status: str = "pending"
    payment_method: str = "kaspi_manual"
    total_kzt: int
    items: list[BookingItemRead]

    model_config = {"from_attributes": True}


class PaymentMarkPaidRequest(BaseModel):
    receipt_file_id: str | None = None


class BookingStatusUpdate(BaseModel):
    status: str
    payment_status: str | None = None


class AvailabilityResponse(BaseModel):
    available: bool
    conflicting_booking_ids: list[int] = Field(default_factory=list)
    message: str


class CatalogResponse(BaseModel):
    products: list[CatalogProductRead]


class ZonesResponse(BaseModel):
    zones: list[ZoneRead]


class BookingListResponse(BaseModel):
    items: list[BookingRead]
    total: int


class SeedResponse(BaseModel):
    club_id: int
    zones: int
    products: int


class ProductAdminUpdate(BaseModel):
    name: str | None = None
    description: str | None = None
    image_url: str | None = None
    price_kzt: int | None = None
    is_active: bool | None = None


class ZoneAdminUpdate(BaseModel):
    name: str | None = None
    description: str | None = None
    image_url: str | None = None
    capacity: int | None = None
    is_active: bool | None = None


class ProductAdminCreate(BaseModel):
    club_id: int = 1
    name: str
    category: str
    unit: str = "item"
    description: str = ""
    image_url: str = ""
    price_kzt: int


class ZoneAdminCreate(BaseModel):
    club_id: int = 1
    name: str
    zone_type: str = "ps"
    description: str = ""
    image_url: str = ""
    capacity: int = 4
