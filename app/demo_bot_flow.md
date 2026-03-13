# Telegram/WhatsApp/Instagram operator flow

## Public booking flow
1. Ask guest name
2. Ask phone
3. Ask date
4. Ask start time
5. Ask duration in hours
6. Ask guest count
7. Ask zone
8. Offer menu items / combos
9. Check availability via `POST /api/availability/check`
10. Create booking via `POST /api/bookings/public`
11. Notify admin

## Manual admin booking
Use `POST /api/bookings/manual` with `x-api-key`.

This is how walk-ins or phone/Instagram/WhatsApp operator bookings enter the same table.

## Concurrency rule
Before create: availability check.
On create: backend checks again and returns `409` if another booking won the race.

So if two users try same slot at once:
- first commit wins
- second gets conflict response
- operator/bot asks to choose another time/zone
