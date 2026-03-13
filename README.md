# PS Club Booking MVP

MVP template for PlayStation club bookings across bot/admin/manual channels.

## Goals
- Take bookings from bot / WhatsApp / Instagram operators
- Prevent double-booking for the same zone and time window
- Allow manual admin bookings directly into the same system
- Keep analytics-ready fact rows for reporting

## Core idea
All channels write into the same `bookings` + `booking_items` tables.
The bot reads availability from the same source, so manual admin bookings are immediately visible.

## Run
```bash
python3.11 -m venv .venv
source .venv/bin/activate
pip install -e .
cp .env.example .env
uvicorn app.main:app --reload --port 8010
```

## Useful endpoints
- `GET /api/healthz`
- `GET /api/catalog`
- `GET /api/zones`
- `PATCH /api/products/{id}` (requires `x-api-key`)
- `PATCH /api/zones/{id}` (requires `x-api-key`)
- `POST /api/availability/check`
- `POST /api/bookings/public`
- `POST /api/bookings/manual` (requires `x-api-key`)
- `GET /api/bookings` (requires `x-api-key`)
- `POST /api/seed`

Images are exposed from `/static/generated/*` and can later be replaced by real files or external URLs via admin updates.

## Booking channels
- `bot`
- `whatsapp`
- `instagram`
- `manual`

## Conflict model
A booking conflicts when:
- same `club_id`
- same `zone_id`
- status in (`pending`, `confirmed`, `seated`)
- time windows overlap

## Average Kazakhstan starter pricing used
- PS hour: 3500 ₸
- 3h PS package: 9500 ₸
- Hookah: 6000 ₸
- Cola 1L: 1200 ₸
- Sandwich: 1800 ₸
- Combo (3h PS + hookah + cola 1L): 15500 ₸
