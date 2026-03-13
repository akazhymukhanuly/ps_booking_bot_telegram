DEFAULT_PRODUCTS = [
    {"name": "PlayStation 1 hour", "category": "gaming", "unit": "hour", "description": "Стандартная игровая сессия на удобной PS-зоне.", "image_url": "/static/generated/zone1.png", "price_kzt": 3500},
    {"name": "PlayStation 3 hours", "category": "gaming", "unit": "package", "description": "Пакет для долгой игры без спешки и лишних пересчётов.", "image_url": "/static/generated/zone2.png", "price_kzt": 9500},
    {"name": "Hookah", "category": "hookah", "unit": "item", "description": "Классический кальян для отдыха компанией.", "image_url": "/static/generated/hookah.png", "price_kzt": 6000},
    {"name": "Cola 1L", "category": "drink", "unit": "item", "description": "Литровая кола на компанию или под комбо.", "image_url": "/static/generated/cola.png", "price_kzt": 1200},
    {"name": "Energy drink", "category": "drink", "unit": "item", "description": "Энергетик для ночных каток и длинных сессий.", "image_url": "/static/generated/cola.png", "price_kzt": 1500},
    {"name": "Water 0.5L", "category": "drink", "unit": "item", "description": "Базовая вода 0.5L.", "image_url": "/static/generated/cola.png", "price_kzt": 500},
    {"name": "Sandwich", "category": "food", "unit": "item", "description": "Быстрый сэндвич, удобно брать во время игры.", "image_url": "/static/generated/sandwich.png", "price_kzt": 1800},
    {"name": "Burger", "category": "food", "unit": "item", "description": "Сытный бургер для полноценного перекуса.", "image_url": "/static/generated/sandwich.png", "price_kzt": 2500},
    {"name": "Fries", "category": "food", "unit": "item", "description": "Картофель фри к напиткам и комбо.", "image_url": "/static/generated/sandwich.png", "price_kzt": 1200},
    {"name": "Combo: 3h PS + hookah + Cola 1L", "category": "combo", "unit": "combo", "description": "Популярное комбо: 3 часа игры, кальян и литр колы.", "image_url": "/static/generated/combo.png", "price_kzt": 15500},
]

def minutes_to_hours(start_minute: int, end_minute: int) -> int:
    duration = max(0, end_minute - start_minute)
    hours = duration / 60
    return max(1, round(hours))
