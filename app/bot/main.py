import asyncio
from datetime import datetime, timedelta

import httpx
from aiogram import Bot, Dispatcher, F
from aiogram.filters import CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.types import (
    CallbackQuery,
    FSInputFile,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    InputMediaPhoto,
    KeyboardButton,
    Message,
    ReplyKeyboardMarkup,
    ReplyKeyboardRemove,
)
from pathlib import Path
import uuid
from aiogram.utils.keyboard import InlineKeyboardBuilder

from app.config import ROOT_DIR, get_settings

settings = get_settings()
bot = Bot(settings.telegram_bot_token)
dp = Dispatcher(storage=MemoryStorage())
API_BASE = f"http://{settings.app_host}:{settings.app_port}/api"
KASPI_PAY_TEXT = "Kaspi перевод: +7 776 677 95 95\nПосле оплаты нажмите 'Я оплатил' и при желании отправьте чек."
ADMIN_IDS = {int(x.strip()) for x in settings.admin_ids.split(',') if x.strip().isdigit()}
STATIC_DIR = ROOT_DIR / "static" / "generated"


class BookingFlow(StatesGroup):
    name = State()
    phone = State()
    date = State()
    start = State()
    duration = State()
    guests = State()
    zone = State()
    menu = State()
    confirm = State()
    payment = State()
    admin_edit = State()
    admin_create = State()


ZONE_DATA = [
    {"id": 1, "name": "PS Zone 1", "description": "Стандартная PS-зона для 2–4 гостей. Удобно для быстрых каток и обычных вечеров.", "image": str(STATIC_DIR / "zone1.png")},
    {"id": 2, "name": "PS Zone 2", "description": "Вторая базовая зона с таким же комфортом, подходит для парных матчей и компании друзей.", "image": str(STATIC_DIR / "zone2.png")},
    {"id": 3, "name": "VIP Zone", "description": "Более просторная VIP-зона для компании, длинных сессий и кальяна.", "image": str(STATIC_DIR / "vip.png")},
]
MENU_DATA = [
    {"id": 3, "name": "Кальян", "description": "Классический кальян для отдыха компанией.", "price": 6000, "image": str(STATIC_DIR / "hookah.png")},
    {"id": 4, "name": "Cola 1L", "description": "Литровая кола на компанию или под комбо.", "price": 1200, "image": str(STATIC_DIR / "cola.png")},
    {"id": 7, "name": "Sandwich", "description": "Быстрый сэндвич, удобно брать во время игры.", "price": 1800, "image": str(STATIC_DIR / "sandwich.png")},
    {"id": 10, "name": "Комбо 3ч + кальян + cola", "description": "Популярное комбо: 3 часа игры, кальян и литр колы.", "price": 15500, "image": str(STATIC_DIR / "combo.png")},
]
zone_names = {x['id']: x['name'] for x in ZONE_DATA}
product_names = {x['id']: x['name'] for x in MENU_DATA}


def main_inline_keyboard(user_id: int) -> InlineKeyboardMarkup:
    rows = [
        [InlineKeyboardButton(text="🎮 Забронировать", callback_data="main:book")],
        [InlineKeyboardButton(text="📋 Меню", callback_data="main:menu"), InlineKeyboardButton(text="🪑 Зоны", callback_data="main:zones")],
    ]
    if user_id in ADMIN_IDS:
        rows.append([InlineKeyboardButton(text="🛠 Админ панель", callback_data="admin:panel")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def contact_keyboard() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[[KeyboardButton(text="Поделиться номером", request_contact=True)], [KeyboardButton(text="Ввести вручную")]],
        resize_keyboard=True,
        one_time_keyboard=True,
    )


def days_inline_keyboard(days: int = 7) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    today = datetime.utcnow().date()
    for i in range(days):
        current = today + timedelta(days=i)
        builder.button(text=current.strftime('%d.%m'), callback_data=f"date:{current.isoformat()}")
    builder.adjust(2)
    return builder.as_markup()


def times_inline_keyboard() -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    for value in ["12:00", "14:00", "16:00", "18:00", "20:00", "22:00"]:
        builder.button(text=value, callback_data=f"time:{value}")
    builder.adjust(2)
    return builder.as_markup()


def duration_inline_keyboard() -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    for value in [1, 2, 3, 4, 5]:
        builder.button(text=f"{value} ч", callback_data=f"duration:{value}")
    builder.adjust(3)
    return builder.as_markup()


def guests_inline_keyboard() -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    for value in [2, 4, 6, 8]:
        builder.button(text=str(value), callback_data=f"guests:{value}")
    builder.adjust(4)
    return builder.as_markup()


def admin_panel_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="📥 Новые брони", callback_data="admin:list:new")],
        [InlineKeyboardButton(text="💰 Оплаты", callback_data="admin:list:payments")],
        [InlineKeyboardButton(text="➕ Добавить меню", callback_data="admin:addmenu")],
        [InlineKeyboardButton(text="🍽 Редактировать меню", callback_data="admin:editmenu:0")],
        [InlineKeyboardButton(text="➕ Добавить зону", callback_data="admin:addzone")],
        [InlineKeyboardButton(text="🪑 Редактировать зоны", callback_data="admin:editzones:0")],
        [InlineKeyboardButton(text="🏠 Главное меню", callback_data="main:back")],
    ])


def booking_action_keyboard(booking_id: int, pay_waiting: bool = False) -> InlineKeyboardMarkup:
    rows = [
        [InlineKeyboardButton(text="✅ Подтвердить бронь", callback_data=f"admin:booking:confirm:{booking_id}")],
        [InlineKeyboardButton(text="❌ Отменить бронь", callback_data=f"admin:booking:cancel:{booking_id}")],
    ]
    if pay_waiting:
        rows.insert(1, [InlineKeyboardButton(text="💰 Подтвердить оплату", callback_data=f"admin:booking:paid:{booking_id}")])
    rows.append([InlineKeyboardButton(text="🏠 К админке", callback_data="admin:panel")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def zone_carousel_keyboard(index: int, total: int, selected_id: int | None = None, admin: bool = False) -> InlineKeyboardMarkup:
    current = ZONE_DATA[index]
    rows = []
    nav = []
    if index > 0:
        nav.append(InlineKeyboardButton(text="⬅️", callback_data=f"zonecard:{index-1}" if not admin else f"adminzone:{index-1}"))
    if index < total - 1:
        nav.append(InlineKeyboardButton(text="➡️", callback_data=f"zonecard:{index+1}" if not admin else f"adminzone:{index+1}"))
    if nav:
        rows.append(nav)
    if admin:
        rows.append([InlineKeyboardButton(text="✏️ Изменить описание", callback_data=f"admin:zone:desc:{current['id']}")])
        rows.append([InlineKeyboardButton(text="🖼 Изменить фото", callback_data=f"admin:zone:image:{current['id']}")])
        rows.append([InlineKeyboardButton(text="🏠 К админке", callback_data="admin:panel")])
    else:
        rows.append([InlineKeyboardButton(text="✅ Выбрать эту зону", callback_data=f"pickzone:{current['id']}")])
        rows.append([InlineKeyboardButton(text="🏠 Главное меню", callback_data="main:back")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def menu_carousel_keyboard(index: int, total: int, admin: bool = False) -> InlineKeyboardMarkup:
    current = MENU_DATA[index]
    rows = []
    nav = []
    if index > 0:
        nav.append(InlineKeyboardButton(text="⬅️", callback_data=f"menucard:{index-1}" if not admin else f"adminmenu:{index-1}"))
    if index < total - 1:
        nav.append(InlineKeyboardButton(text="➡️", callback_data=f"menucard:{index+1}" if not admin else f"adminmenu:{index+1}"))
    if nav:
        rows.append(nav)
    if admin:
        rows.append([InlineKeyboardButton(text="✏️ Изменить описание", callback_data=f"admin:menu:desc:{current['id']}")])
        rows.append([InlineKeyboardButton(text="💵 Изменить цену", callback_data=f"admin:menu:price:{current['id']}")])
        rows.append([InlineKeyboardButton(text="🖼 Изменить фото", callback_data=f"admin:menu:image:{current['id']}")])
        rows.append([InlineKeyboardButton(text="🏠 К админке", callback_data="admin:panel")])
    else:
        rows.append([InlineKeyboardButton(text="➕ Добавить", callback_data=f"addmenu:{current['id']}"), InlineKeyboardButton(text="✅ Готово", callback_data="menu:done")])
        rows.append([InlineKeyboardButton(text="🏠 Главное меню", callback_data="main:back")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def confirm_inline_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="✅ Подтвердить", callback_data="confirm:yes")], [InlineKeyboardButton(text="❌ Отменить", callback_data="confirm:no")]])


def payment_inline_keyboard(booking_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="💸 Я оплатил", callback_data=f"paid:{booking_id}")], [InlineKeyboardButton(text="❌ Отменить", callback_data=f"cancelpay:{booking_id}")]])


async def api_post(path: str, payload: dict, headers: dict | None = None):
    async with httpx.AsyncClient(timeout=30) as client:
        return await client.post(f"{API_BASE}{path}", json=payload, headers=headers)


async def api_get(path: str, headers: dict | None = None):
    async with httpx.AsyncClient(timeout=30) as client:
        return await client.get(f"{API_BASE}{path}", headers=headers)


async def api_patch(path: str, payload: dict, headers: dict | None = None):
    async with httpx.AsyncClient(timeout=30) as client:
        return await client.patch(f"{API_BASE}{path}", json=payload, headers=headers)


def render_menu_summary(items: list[dict]) -> str:
    if not items:
        return "Без доп. позиций"
    return ", ".join(product_names.get(item['product_id'], str(item['product_id'])) for item in items)


async def notify_admins(text: str):
    for admin_id in ADMIN_IDS:
        try:
            await bot.send_message(admin_id, text)
        except Exception:
            pass


async def send_zone_card(target_message: Message, index: int, admin: bool = False):
    zone = ZONE_DATA[index]
    caption = f"{zone['name']}\n\n{zone['description']}"
    await target_message.answer_photo(FSInputFile(zone['image']), caption=caption, reply_markup=zone_carousel_keyboard(index, len(ZONE_DATA), admin=admin))


async def send_menu_card(target_message: Message, index: int, admin: bool = False):
    item = MENU_DATA[index]
    caption = f"{item['name']}\n{item['price']} ₸\n\n{item['description']}"
    await target_message.answer_photo(FSInputFile(item['image']), caption=caption, reply_markup=menu_carousel_keyboard(index, len(MENU_DATA), admin=admin))


async def edit_zone_card(callback: CallbackQuery, index: int, admin: bool = False):
    zone = ZONE_DATA[index]
    media = InputMediaPhoto(media=FSInputFile(zone['image']), caption=f"{zone['name']}\n\n{zone['description']}")
    await callback.message.edit_media(media=media, reply_markup=zone_carousel_keyboard(index, len(ZONE_DATA), admin=admin))


async def edit_menu_card(callback: CallbackQuery, index: int, admin: bool = False):
    item = MENU_DATA[index]
    media = InputMediaPhoto(media=FSInputFile(item['image']), caption=f"{item['name']}\n{item['price']} ₸\n\n{item['description']}")
    await callback.message.edit_media(media=media, reply_markup=menu_carousel_keyboard(index, len(MENU_DATA), admin=admin))


@dp.message(CommandStart())
async def start(message: Message, state: FSMContext):
    await state.clear()
    await message.answer("PS Club Booking test bot. Выберите действие:", reply_markup=main_inline_keyboard(message.from_user.id))


@dp.callback_query(F.data == "main:menu")
async def cb_menu(callback: CallbackQuery):
    await send_menu_card(callback.message, 0, admin=False)
    await callback.answer()


@dp.callback_query(F.data == "main:zones")
async def cb_zones(callback: CallbackQuery):
    await send_zone_card(callback.message, 0, admin=False)
    await callback.answer()


@dp.callback_query(F.data == "main:book")
async def begin_booking(callback: CallbackQuery, state: FSMContext):
    await state.clear()
    await callback.message.answer("Как вас зовут?", reply_markup=ReplyKeyboardRemove())
    await state.set_state(BookingFlow.name)
    await callback.answer()


@dp.callback_query(F.data == "main:back")
async def main_back(callback: CallbackQuery):
    await callback.message.answer("Главное меню", reply_markup=main_inline_keyboard(callback.from_user.id))
    await callback.answer()


@dp.callback_query(F.data.startswith("zonecard:"))
async def zone_card_nav(callback: CallbackQuery):
    index = int(callback.data.split(":", 1)[1])
    await edit_zone_card(callback, index, admin=False)
    await callback.answer()


@dp.callback_query(F.data.startswith("menucard:"))
async def menu_card_nav(callback: CallbackQuery):
    index = int(callback.data.split(":", 1)[1])
    await edit_menu_card(callback, index, admin=False)
    await callback.answer()


@dp.callback_query(F.data.startswith("pickzone:"))
async def pick_zone_direct(callback: CallbackQuery, state: FSMContext):
    zone_id = int(callback.data.split(":", 1)[1])
    zone_name = zone_names[zone_id]
    await state.update_data(zone_id=zone_id, zone_name=zone_name, items=[])
    await callback.message.answer("Теперь выберите позиции меню:")
    await send_menu_card(callback.message, 0, admin=False)
    await state.set_state(BookingFlow.menu)
    await callback.answer(f"Выбрано: {zone_name}")


@dp.callback_query(F.data.startswith("addmenu:"))
async def add_menu_direct(callback: CallbackQuery, state: FSMContext):
    product_id = int(callback.data.split(":", 1)[1])
    data = await state.get_data()
    items = data.get('items', [])
    items.append({"product_id": product_id, "quantity": 1})
    await state.update_data(items=items)
    await callback.answer(f"Добавлено: {product_names.get(product_id, 'позиция')}")


@dp.callback_query(F.data == "admin:panel")
async def admin_panel(callback: CallbackQuery):
    if callback.from_user.id not in ADMIN_IDS:
        await callback.answer("Нет доступа", show_alert=True)
        return
    await callback.message.answer("Админ панель", reply_markup=admin_panel_keyboard())
    await callback.answer()


@dp.callback_query(F.data == "admin:list:new")
async def admin_list_new(callback: CallbackQuery):
    if callback.from_user.id not in ADMIN_IDS:
        await callback.answer("Нет доступа", show_alert=True)
        return
    resp = await api_get("/bookings", headers={"x-api-key": settings.internal_api_key})
    data = resp.json() if resp.status_code == 200 else {"items": []}
    items = data.get("items", [])[:5]
    if not items:
        await callback.message.answer("Новых броней пока нет.", reply_markup=admin_panel_keyboard())
    else:
        for i in items:
            text = f"Бронь #{i['id']}\n{i['booking_date']} {i['start_minute']//60:02d}:{i['start_minute']%60:02d}\nКлиент: {i['customer_name']}\nСумма: {i['total_kzt']} ₸\nСтатус: {i['status']}\nОплата: {i['payment_status']}"
            await callback.message.answer(text, reply_markup=booking_action_keyboard(i['id'], pay_waiting=i.get('payment_status') != 'pending'))
    await callback.answer()


@dp.callback_query(F.data == "admin:list:payments")
async def admin_list_payments(callback: CallbackQuery):
    if callback.from_user.id not in ADMIN_IDS:
        await callback.answer("Нет доступа", show_alert=True)
        return
    resp = await api_get("/bookings", headers={"x-api-key": settings.internal_api_key})
    data = resp.json() if resp.status_code == 200 else {"items": []}
    items = [x for x in data.get("items", []) if x.get("payment_status") != "pending"][:5]
    if not items:
        await callback.message.answer("Оплат на проверке пока нет.", reply_markup=admin_panel_keyboard())
    else:
        for i in items:
            text = f"Оплата по брони #{i['id']}\nКлиент: {i['customer_name']}\nСумма: {i['total_kzt']} ₸\nСтатус оплаты: {i['payment_status']}"
            await callback.message.answer(text, reply_markup=booking_action_keyboard(i['id'], pay_waiting=True))
    await callback.answer()


@dp.callback_query(F.data == "admin:addmenu")
async def admin_add_menu(callback: CallbackQuery, state: FSMContext):
    await state.set_state(BookingFlow.admin_create)
    await state.update_data(admin_create_type="menu")
    await callback.message.answer("Отправьте новую позицию меню одной строкой в формате:\nНазвание | категория | цена | описание\nПример:\nMojito | drink | 1800 | Освежающий безалкогольный напиток")
    await callback.answer()


@dp.callback_query(F.data == "admin:addzone")
async def admin_add_zone(callback: CallbackQuery, state: FSMContext):
    await state.set_state(BookingFlow.admin_create)
    await state.update_data(admin_create_type="zone")
    await callback.message.answer("Отправьте новую зону одной строкой в формате:\nНазвание | вместимость | тип | описание\nПример:\nPS Zone 4 | 4 | ps | Уютная зона для небольшой компании")
    await callback.answer()


@dp.callback_query(F.data == "admin:editmenu:0")
async def admin_edit_menu(callback: CallbackQuery):
    if callback.from_user.id not in ADMIN_IDS:
        await callback.answer("Нет доступа", show_alert=True)
        return
    await send_menu_card(callback.message, 0, admin=True)
    await callback.answer()


@dp.callback_query(F.data == "admin:editzones:0")
async def admin_edit_zones(callback: CallbackQuery):
    if callback.from_user.id not in ADMIN_IDS:
        await callback.answer("Нет доступа", show_alert=True)
        return
    await send_zone_card(callback.message, 0, admin=True)
    await callback.answer()


@dp.callback_query(F.data.startswith("adminmenu:"))
async def admin_menu_nav(callback: CallbackQuery):
    index = int(callback.data.split(":", 1)[1])
    await edit_menu_card(callback, index, admin=True)
    await callback.answer()


@dp.callback_query(F.data.startswith("adminzone:"))
async def admin_zone_nav(callback: CallbackQuery):
    index = int(callback.data.split(":", 1)[1])
    await edit_zone_card(callback, index, admin=True)
    await callback.answer()


@dp.callback_query(F.data.startswith("admin:menu:desc:"))
async def admin_menu_desc(callback: CallbackQuery, state: FSMContext):
    product_id = int(callback.data.split(":")[-1])
    await state.set_state(BookingFlow.admin_edit)
    await state.update_data(admin_edit_type="menu_desc", target_id=product_id)
    await callback.message.answer("Отправьте новый текст описания для этой позиции меню.")
    await callback.answer()


@dp.callback_query(F.data.startswith("admin:menu:price:"))
async def admin_menu_price(callback: CallbackQuery, state: FSMContext):
    product_id = int(callback.data.split(":")[-1])
    await state.set_state(BookingFlow.admin_edit)
    await state.update_data(admin_edit_type="menu_price", target_id=product_id)
    await callback.message.answer("Отправьте новую цену цифрой, например 6500")
    await callback.answer()


@dp.callback_query(F.data.startswith("admin:menu:image:"))
async def admin_menu_image(callback: CallbackQuery, state: FSMContext):
    product_id = int(callback.data.split(":")[-1])
    await state.set_state(BookingFlow.admin_edit)
    await state.update_data(admin_edit_type="menu_image", target_id=product_id)
    await callback.message.answer("Отправьте новый image_url для этой позиции меню.")
    await callback.answer()


@dp.callback_query(F.data.startswith("admin:zone:desc:"))
async def admin_zone_desc(callback: CallbackQuery, state: FSMContext):
    zone_id = int(callback.data.split(":")[-1])
    await state.set_state(BookingFlow.admin_edit)
    await state.update_data(admin_edit_type="zone_desc", target_id=zone_id)
    await callback.message.answer("Отправьте новое описание для этой зоны.")
    await callback.answer()


@dp.callback_query(F.data.startswith("admin:zone:image:"))
async def admin_zone_image(callback: CallbackQuery, state: FSMContext):
    zone_id = int(callback.data.split(":")[-1])
    await state.set_state(BookingFlow.admin_edit)
    await state.update_data(admin_edit_type="zone_image", target_id=zone_id)
    await callback.message.answer("Отправьте новый image_url для этой зоны.")
    await callback.answer()


@dp.message(BookingFlow.admin_create)
async def process_admin_create(message: Message, state: FSMContext):
    data = await state.get_data()
    create_type = data.get("admin_create_type")
    text = (message.text or '').strip()
    headers = {"x-api-key": settings.internal_api_key}
    try:
        if create_type == "menu":
            name, category, price, description = [x.strip() for x in text.split("|", 3)]
            resp = await api_post("/products", {"club_id": 1, "name": name, "category": category, "unit": "item", "description": description, "image_url": "/static/generated/cola.png", "price_kzt": int(price)}, headers=headers)
            product_id = resp.json().get("product_id")
            MENU_DATA.append({"id": product_id, "name": name, "description": description, "price": int(price), "image": str(STATIC_DIR / "cola.png")})
            product_names[product_id] = name
            await message.answer(f"Новая позиция меню добавлена: {name}", reply_markup=admin_panel_keyboard())
        elif create_type == "zone":
            name, capacity, zone_type, description = [x.strip() for x in text.split("|", 3)]
            resp = await api_post("/zones", {"club_id": 1, "name": name, "capacity": int(capacity), "zone_type": zone_type, "description": description, "image_url": "/static/generated/zone1.png"}, headers=headers)
            zone_id = resp.json().get("zone_id")
            ZONE_DATA.append({"id": zone_id, "name": name, "description": description, "image": str(STATIC_DIR / "zone1.png")})
            zone_names[zone_id] = name
            await message.answer(f"Новая зона добавлена: {name}", reply_markup=admin_panel_keyboard())
        else:
            await message.answer("Не понял тип добавления.")
    except Exception:
        await message.answer("Не удалось добавить. Проверь формат сообщения и попробуй ещё раз.")
        return
    await state.clear()


@dp.message(BookingFlow.admin_edit, F.photo)
async def process_admin_edit_photo(message: Message, state: FSMContext):
    data = await state.get_data()
    edit_type = data.get("admin_edit_type")
    target_id = data.get("target_id")
    if edit_type not in {"menu_image", "zone_image"}:
        await message.answer("Сейчас здесь ожидается текст, а не фото.")
        return
    out_dir = STATIC_DIR / "uploads"
    out_dir.mkdir(parents=True, exist_ok=True)
    file = await bot.get_file(message.photo[-1].file_id)
    name = f"{edit_type}-{target_id}-{uuid.uuid4().hex[:8]}.jpg"
    dest = out_dir / name
    await bot.download_file(file.file_path, destination=dest)
    rel_url = f"/static/generated/uploads/{name}"
    headers = {"x-api-key": settings.internal_api_key}
    if edit_type == "menu_image":
        await api_patch(f"/products/{target_id}", {"image_url": rel_url}, headers=headers)
        for item in MENU_DATA:
            if item['id'] == target_id:
                item['image'] = str(dest)
                break
        await message.answer("Фото меню обновлено.", reply_markup=main_inline_keyboard(message.from_user.id))
    else:
        await api_patch(f"/zones/{target_id}", {"image_url": rel_url}, headers=headers)
        for item in ZONE_DATA:
            if item['id'] == target_id:
                item['image'] = str(dest)
                break
        await message.answer("Фото зоны обновлено.", reply_markup=main_inline_keyboard(message.from_user.id))
    await state.clear()


@dp.message(BookingFlow.admin_edit)
async def process_admin_edit(message: Message, state: FSMContext):
    data = await state.get_data()
    edit_type = data.get("admin_edit_type")
    target_id = data.get("target_id")
    text = (message.text or '').strip()
    headers = {"x-api-key": settings.internal_api_key}
    if edit_type == "menu_desc":
        await api_patch(f"/products/{target_id}", {"description": text}, headers=headers)
        for item in MENU_DATA:
            if item['id'] == target_id:
                item['description'] = text
                break
        await message.answer("Описание меню обновлено.", reply_markup=main_inline_keyboard(message.from_user.id))
    elif edit_type == "menu_price":
        price = int(text)
        await api_patch(f"/products/{target_id}", {"price_kzt": price}, headers=headers)
        for item in MENU_DATA:
            if item['id'] == target_id:
                item['price'] = price
                break
        await message.answer("Цена обновлена.", reply_markup=main_inline_keyboard(message.from_user.id))
    elif edit_type == "menu_image":
        await api_patch(f"/products/{target_id}", {"image_url": text}, headers=headers)
        await message.answer("image_url для меню обновлён.", reply_markup=main_inline_keyboard(message.from_user.id))
    elif edit_type == "zone_desc":
        await api_patch(f"/zones/{target_id}", {"description": text}, headers=headers)
        for item in ZONE_DATA:
            if item['id'] == target_id:
                item['description'] = text
                break
        await message.answer("Описание зоны обновлено.", reply_markup=main_inline_keyboard(message.from_user.id))
    elif edit_type == "zone_image":
        await api_patch(f"/zones/{target_id}", {"image_url": text}, headers=headers)
        await message.answer("image_url для зоны обновлён.", reply_markup=main_inline_keyboard(message.from_user.id))
    else:
        await message.answer("Не понял режим редактирования.")
    await state.clear()


@dp.message(BookingFlow.name)
async def capture_name(message: Message, state: FSMContext):
    await state.update_data(customer_name=(message.text or '').strip())
    await message.answer("Поделитесь номером телефона. Важно: request_contact в Telegram бывает только через обычную кнопку — это единственное исключение, остальное уже inline.", reply_markup=contact_keyboard())
    await state.set_state(BookingFlow.phone)


@dp.message(BookingFlow.phone, F.contact)
async def capture_phone_contact(message: Message, state: FSMContext):
    phone = message.contact.phone_number if message.contact else ''
    await state.update_data(customer_phone=phone)
    await message.answer("Выберите дату брони:", reply_markup=ReplyKeyboardRemove())
    await message.answer("Ближайшие даты:", reply_markup=days_inline_keyboard())
    await state.set_state(BookingFlow.date)


@dp.message(BookingFlow.phone)
async def capture_phone_text(message: Message, state: FSMContext):
    raw = (message.text or '').strip()
    if raw == "Ввести вручную":
        await message.answer("Введите телефон вручную, например +77770001122", reply_markup=ReplyKeyboardRemove())
        return
    digits = sum(ch.isdigit() for ch in raw)
    if digits < 10:
        await message.answer("Не вижу нормальный номер. Либо нажмите 'Поделиться номером', либо введите его вручную целиком.", reply_markup=contact_keyboard())
        return
    await state.update_data(customer_phone=raw)
    await message.answer("Выберите дату брони:", reply_markup=ReplyKeyboardRemove())
    await message.answer("Ближайшие даты:", reply_markup=days_inline_keyboard())
    await state.set_state(BookingFlow.date)


@dp.callback_query(BookingFlow.date, F.data.startswith("date:"))
async def pick_date(callback: CallbackQuery, state: FSMContext):
    selected = callback.data.split(":", 1)[1]
    await state.update_data(booking_date=selected)
    await callback.message.edit_text(f"Дата выбрана: {selected}")
    await callback.message.answer("Выберите время начала:", reply_markup=times_inline_keyboard())
    await state.set_state(BookingFlow.start)
    await callback.answer()


@dp.callback_query(BookingFlow.start, F.data.startswith("time:"))
async def pick_time(callback: CallbackQuery, state: FSMContext):
    selected = callback.data.split(":", 1)[1]
    hh, mm = selected.split(":", 1)
    start_minute = int(hh) * 60 + int(mm)
    await state.update_data(start_minute=start_minute)
    await callback.message.edit_text(f"Время выбрано: {selected}")
    await callback.message.answer("На сколько часов бронь?", reply_markup=duration_inline_keyboard())
    await state.set_state(BookingFlow.duration)
    await callback.answer()


@dp.callback_query(BookingFlow.duration, F.data.startswith("duration:"))
async def pick_duration(callback: CallbackQuery, state: FSMContext):
    hours = int(callback.data.split(":", 1)[1])
    data = await state.get_data()
    end_minute = data['start_minute'] + hours * 60
    await state.update_data(duration_hours=hours, end_minute=end_minute)
    await callback.message.edit_text(f"Длительность: {hours} ч")
    await callback.message.answer("Сколько гостей?", reply_markup=guests_inline_keyboard())
    await state.set_state(BookingFlow.guests)
    await callback.answer()


@dp.callback_query(BookingFlow.guests, F.data.startswith("guests:"))
async def pick_guests(callback: CallbackQuery, state: FSMContext):
    guests = int(callback.data.split(":", 1)[1])
    await state.update_data(guest_count=guests)
    await callback.message.edit_text(f"Гостей: {guests}")
    await callback.message.answer("Выберите зону:")
    await send_zone_card(callback.message, 0, admin=False)
    await state.set_state(BookingFlow.zone)
    await callback.answer()


@dp.callback_query(BookingFlow.menu, F.data == "menu:done")
async def menu_done(callback: CallbackQuery, state: FSMContext):
    data = await state.get_data()
    items = data.get('items', [])
    summary = (
        f"Бронь:\n"
        f"Имя: {data['customer_name']}\n"
        f"Телефон: {data['customer_phone']}\n"
        f"Дата: {data['booking_date']}\n"
        f"Время: {data['start_minute']//60:02d}:{data['start_minute']%60:02d}\n"
        f"Часов: {data['duration_hours']}\n"
        f"Гостей: {data['guest_count']}\n"
        f"Зона: {data['zone_name']}\n"
        f"Меню: {render_menu_summary(items)}"
    )
    await callback.message.answer(summary, reply_markup=confirm_inline_keyboard())
    await state.set_state(BookingFlow.confirm)
    await callback.answer()


@dp.callback_query(BookingFlow.confirm, F.data == 'confirm:no')
async def cancel_booking(callback: CallbackQuery, state: FSMContext):
    await state.clear()
    await callback.message.answer("Бронь отменена.", reply_markup=main_inline_keyboard(callback.from_user.id))
    await callback.answer()


@dp.callback_query(BookingFlow.confirm, F.data == 'confirm:yes')
async def confirm_booking(callback: CallbackQuery, state: FSMContext):
    data = await state.get_data()
    payload = {
        "club_id": 1,
        "zone_id": data['zone_id'],
        "source_channel": "bot",
        "customer_name": data['customer_name'],
        "customer_phone": data['customer_phone'],
        "booking_date": data['booking_date'],
        "start_minute": data['start_minute'],
        "end_minute": data['end_minute'],
        "guest_count": data['guest_count'],
        "comment": "telegram bot booking",
        "items": data.get('items', []),
    }
    response = await api_post('/bookings/public', payload)
    if response.status_code == 409:
        await callback.message.answer("Этот слот уже занят. Выберите другое время или другую зону.", reply_markup=main_inline_keyboard(callback.from_user.id))
        await state.clear()
        await callback.answer()
        return
    if response.status_code >= 400:
        await callback.message.answer("Не удалось создать бронь. Попробуйте ещё раз.", reply_markup=main_inline_keyboard(callback.from_user.id))
        await state.clear()
        await callback.answer()
        return
    booking = response.json()
    await state.update_data(booking_id=booking['id'])
    await callback.message.answer(f"Бронь #{booking['id']} создана.\nИтого: {booking['total_kzt']} ₸\n\n{KASPI_PAY_TEXT}", reply_markup=payment_inline_keyboard(booking['id']))
    await state.set_state(BookingFlow.payment)
    await notify_admins(f"Новая бронь #{booking['id']}\nКлиент: {booking['customer_name']} {booking['customer_phone']}\nДата: {booking['booking_date']}\nВремя: {booking['start_minute']//60:02d}:{booking['start_minute']%60:02d}-{booking['end_minute']//60:02d}:{booking['end_minute']%60:02d}\nГостей: {booking['guest_count']}\nИтого: {booking['total_kzt']} ₸")
    await callback.answer()


@dp.callback_query(BookingFlow.payment, F.data.startswith('paid:'))
async def mark_paid(callback: CallbackQuery, state: FSMContext):
    booking_id = int(callback.data.split(':', 1)[1])
    await api_post(f"/bookings/{booking_id}/mark-paid", {"receipt_file_id": None})
    await callback.message.answer("Принято. Если есть чек, отправьте его следующим сообщением. Админам ушло уведомление.")
    await notify_admins(f"Клиент отметил оплату по брони #{booking_id}. Проверьте Kaspi и, если нужно, чек.")
    await callback.answer("Отметил как оплачено")


@dp.callback_query(F.data.startswith('admin:booking:confirm:'))
async def admin_confirm_booking(callback: CallbackQuery):
    booking_id = int(callback.data.split(':')[-1])
    await api_patch(f"/bookings/{booking_id}/status", {"status": "confirmed"}, headers={"x-api-key": settings.internal_api_key})
    await callback.message.answer(f"Бронь #{booking_id} подтверждена.", reply_markup=admin_panel_keyboard())
    await callback.answer()


@dp.callback_query(F.data.startswith('admin:booking:paid:'))
async def admin_confirm_payment(callback: CallbackQuery):
    booking_id = int(callback.data.split(':')[-1])
    await api_patch(f"/bookings/{booking_id}/status", {"status": "confirmed", "payment_status": "paid"}, headers={"x-api-key": settings.internal_api_key})
    await callback.message.answer(f"Оплата по брони #{booking_id} подтверждена.", reply_markup=admin_panel_keyboard())
    await callback.answer()


@dp.callback_query(F.data.startswith('admin:booking:cancel:'))
async def admin_cancel_booking(callback: CallbackQuery):
    booking_id = int(callback.data.split(':')[-1])
    await api_patch(f"/bookings/{booking_id}/status", {"status": "cancelled"}, headers={"x-api-key": settings.internal_api_key})
    await callback.message.answer(f"Бронь #{booking_id} отменена.", reply_markup=admin_panel_keyboard())
    await callback.answer()


@dp.callback_query(BookingFlow.payment, F.data.startswith('cancelpay:'))
async def cancel_payment(callback: CallbackQuery, state: FSMContext):
    await state.clear()
    await callback.message.answer("Окей, оплату не продолжаем.", reply_markup=main_inline_keyboard(callback.from_user.id))
    await callback.answer()


@dp.message(BookingFlow.payment, F.photo)
async def receive_receipt(message: Message, state: FSMContext):
    data = await state.get_data()
    booking_id = data.get('booking_id')
    if not booking_id:
        await message.answer("Не вижу активную бронь для чека.")
        return
    file_id = message.photo[-1].file_id
    await api_post(f"/bookings/{booking_id}/mark-paid", {"receipt_file_id": file_id})
    await message.answer("Чек получил. Передаю админам на проверку.", reply_markup=ReplyKeyboardRemove())
    for admin_id in ADMIN_IDS:
        try:
            await bot.send_photo(admin_id, photo=file_id, caption=f"Чек по брони #{booking_id}. Проверьте оплату вручную.")
        except Exception:
            pass
    await state.clear()


async def main():
    async with httpx.AsyncClient(timeout=30) as client:
        await client.post(f"{API_BASE}/seed")
    await dp.start_polling(bot)


if __name__ == '__main__':
    asyncio.run(main())
