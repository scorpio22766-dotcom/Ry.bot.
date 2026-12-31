import asyncio
import logging
import os
import sqlite3
import re

import aiohttp
from aiogram import Bot, Dispatcher, F
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import (
    Message,
    CallbackQuery,
    InlineKeyboardMarkup,
    InlineKeyboardButton,
    ReplyKeyboardRemove,
)
from aiohttp import web

# --- Переменные окружения ---
BOT_TOKEN = os.getenv("BOT_TOKEN")
if not BOT_TOKEN:
    raise RuntimeError("Не задана переменная окружения BOT_TOKEN")

ADMIN_ID = int(os.getenv("ADMIN_ID", "0"))

logging.basicConfig(level=logging.INFO)

bot = Bot(
    token=BOT_TOKEN,
    default=DefaultBotProperties(parse_mode=ParseMode.HTML),
)
dp = Dispatcher()

# ---------- Адреса ----------
ADDRESSES = {
    "Владимирский проспект": ["дом 2", "дом 4", "дом 6", "дом 8", "дом 10"],
    "ул. Петренко": ["дом 1", "дом 3", "дом 5", "дом 7"],
    "Невский проспект": ["дом 15", "дом 17", "дом 19", "дом 21"],
    "ул. Ленина": ["дом 4", "дом 8", "дом 12", "дом 16"],
    "Садовая улица": ["дом 2", "дом 6", "дом 10"],
    "ул. Гагарина": ["дом 3", "дом 9", "дом 15"],
    "Московский проспект": ["дом 5", "дом 10", "дом 15", "дом 20"],
    "ул. Пушкина": ["дом 1", "дом 2", "дом 3", "дом 4"],
    "Лиговский проспект": ["дом 30", "дом 32", "дом 34"],
    "ул. Мира": ["дом 7", "дом 14", "дом 21"],
}

FLOORS = [str(i) for i in range(1, 17)]

SERVICES = [
    "🔧 Сантехника (кран, трубы, унитаз)",
    "⚡ Электрика (розетки, проводка)",
    "🔨 Мелкий ремонт (полки, двери)",
    "❄️ Кондиционеры",
    "🧱 Плитка / отделка",
    "🚪 Сборка мебели",
]

# ---------- БД ----------
DB = "bot.db"

def init_db():
    conn = sqlite3.connect(DB)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS orders (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER,
            username TEXT,
            name TEXT,
            phone TEXT,
            street TEXT,
            house TEXT,
            floor TEXT,
            apartment TEXT,
            service TEXT,
            comment TEXT,
            status TEXT DEFAULT 'new',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)
    conn.commit()
    conn.close()

def save_order(user_id, username, name, phone, street, house, floor, apartment, service, comment):
    conn = sqlite3.connect(DB)
    cur = conn.execute(
        """INSERT INTO orders
           (user_id, username, name, phone, street, house, floor, apartment, service, comment)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (user_id, username, name, phone, street, house, floor, apartment, service, comment),
    )
    conn.commit()
    order_id = cur.lastrowid
    conn.close()
    return order_id

# ---------- Клавиатуры ----------
def streets_kb():
    streets = list(ADDRESSES.keys())
    rows = []
    for i in range(0, len(streets), 2):
        rows.append([
            InlineKeyboardButton(text=s, callback_data=f"street:{s}")
            for s in streets[i:i + 2]
        ])
    return InlineKeyboardMarkup(inline_keyboard=rows)

def houses_kb(street):
    houses = ADDRESSES[street]
    rows = []
    for i in range(0, len(houses), 2):
        rows.append([
            InlineKeyboardButton(text=h, callback_data=f"house:{h}")
            for h in houses[i:i + 2]
        ])
    rows.append([InlineKeyboardButton(text="⬅️ Назад", callback_data="back:street")])
    return InlineKeyboardMarkup(inline_keyboard=rows)

def floors_kb():
    rows = []
    for i in range(0, len(FLOORS), 4):
        rows.append([
            InlineKeyboardButton(text=f, callback_data=f"floor:{f}")
            for f in FLOORS[i:i + 4]
        ])
    rows.append([InlineKeyboardButton(text="⬅️ Назад", callback_data="back:house")])
    return InlineKeyboardMarkup(inline_keyboard=rows)

def services_kb():
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=s, callback_data=f"svc:{i}")]
        for i, s in enumerate(SERVICES)
    ])

def confirm_kb():
    return InlineKeyboardMarkup(inline_keyboard=[[
        InlineKeyboardButton(text="✅ Да", callback_data="confirm:yes"),
        InlineKeyboardButton(text="❌ Нет", callback_data="confirm:no"),
    ]])

# ---------- Состояния ----------
class OrderForm(StatesGroup):
    street = State()
    house = State()
    floor = State()
    apartment = State()
    service = State()
    name = State()
    phone = State()
    comment = State()
    confirm = State()

# ---------- /start ----------
@dp.message(Command("start"))
async def cmd_start(message: Message, state: FSMContext):
    await state.clear()
    await message.answer(
        "👋 <b>Привет! Это «Почини.ру»</b> — сервис вызова мастера на дом.\n\n"
        "🛠 Сантехника, электрика, мелкий ремонт, кондиционеры, плитка, сборка мебели.\n\n"
        "👇 <b>Выберите улицу:</b>",
        reply_markup=streets_kb(),
    )
    await state.set_state(OrderForm.street)

# ---------- Улица ----------
@dp.callback_query(OrderForm.street, F.data.startswith("street:"))
async def on_street(cb: CallbackQuery, state: FSMContext):
    street = cb.data.split(":", 1)[1]
    await state.update_data(street=street)
    await cb.answer()
    await cb.message.edit_text(
        f"🏠 Улица: <b>{street}</b>\n\nВыберите дом:",
        reply_markup=houses_kb(street),
    )
    await state.set_state(OrderForm.house)

# ---------- Дом ----------
@dp.callback_query(OrderForm.house, F.data.startswith("house:"))
async def on_house(cb: CallbackQuery, state: FSMContext):
    house = cb.data.split(":", 1)[1]
    data = await state.get_data()
    await state.update_data(house=house)
    await cb.answer()
    await cb.message.edit_text(
        f"🏠 {data['street']}, <b>{house}</b>\n\nВыберите этаж:",
        reply_markup=floors_kb(),
    )
    await state.set_state(OrderForm.floor)

# ---------- Этаж ----------
@dp.callback_query(OrderForm.floor, F.data.startswith("floor:"))
async def on_floor(cb: CallbackQuery, state: FSMContext):
    floor = cb.data.split(":", 1)[1]
    data = await state.get_data()
    await state.update_data(floor=floor)
    await cb.answer()
    await cb.message.edit_text(
        f"🏠 {data['street']}, {data['house']}, этаж <b>{floor}</b>\n\n"
        "✍️ Напишите номер квартиры:"
    )
    await state.set_state(OrderForm.apartment)

# ---------- Квартира ----------
@dp.message(OrderForm.apartment, F.text)
async def on_apartment(message: Message, state: FSMContext):
    apt = message.text.strip()
    if not apt.isdigit() or not (1 <= int(apt) <= 1000):
        await message.answer("🤔 Введите номер квартиры цифрами:")
        return
    data = await state.get_data()
    await state.update_data(apartment=apt)
    await message.answer(
        f"🏠 <b>Адрес:</b> {data['street']}, {data['house']}, "
        f"этаж {data['floor']}, кв. {apt}\n\n"
        "Выберите услугу 👇",
        reply_markup=services_kb(),
    )
    await state.set_state(OrderForm.service)

# ---------- Услуга ----------
@dp.callback_query(OrderForm.service, F.data.startswith("svc:"))
async def on_service(cb: CallbackQuery, state: FSMContext):
    idx = int(cb.data.split(":")[1])
    service = SERVICES[idx]
    data = await state.get_data()
    await state.update_data(service=service)
    await cb.answer("Услуга выбрана ✅")
    await cb.message.edit_text(
        f"🛠 Услуга: <b>{service}</b>\n\n"
        "✍️ Напишите ваше <b>имя</b>:"
    )
    await state.set_state(OrderForm.name)

# ---------- Имя ----------
@dp.message(OrderForm.name, F.text)
async def on_name(message: Message, state: FSMContext):
    name = message.text.strip()
    if len(name) < 2:
        await message.answer("🤔 Напишите имя (минимум 2 буквы):")
        return
    await state.update_data(name=name)
    await message.answer(
        f"👤 Имя: <b>{name}</b>\n\n"
        "📞 Напишите ваш <b>номер телефона</b>:\n"
        "<i>например: +7 999 123-45-67</i>"
    )
    await state.set_state(OrderForm.phone)

# ---------- Телефон ----------
@dp.message(OrderForm.phone, F.text)
async def on_phone(message: Message, state: FSMContext):
    phone = message.text.strip()
    digits = re.sub(r"\D", "", phone)
    if len(digits) < 10:
        await message.answer("🤔 Введите корректный номер телефона:")
        return
    await state.update_data(phone=phone)
    await message.answer(
        f"📞 Телефон: <b>{phone}</b>\n\n"
        "💬 Напишите комментарий (что случилось) или нажмите /skip, чтобы пропустить:"
    )
    await state.set_state(OrderForm.comment)

# ---------- Комментарий ----------
@dp.message(OrderForm.comment, F.text)
async def on_comment(message: Message, state: FSMContext):
    comment = message.text.strip()
    data = await state.get_data()
    await state.update_data(comment=comment)
    await message.answer(
        "📋 <b>Проверьте заявку:</b>\n\n"
        f"🏠 {data['street']}, {data['house']}\n"
        f"📐 Этаж: {data['floor']}\n"
        f"🚪 Квартира: {data['apartment']}\n"
        f"🛠 Услуга: {data['service']}\n"
        f"👤 Имя: {data['name']}\n"
        f"📞 Телефон: {data['phone']}\n"
        f"💬 Комментарий: {comment}\n\n"
        "Всё верно?",
        reply_markup=confirm_kb(),
    )
    await state.set_state(OrderForm.confirm)

@dp.message(OrderForm.comment, Command("skip"))
async def on_skip_comment(message: Message, state: FSMContext):
    data = await state.get_data()
    await state.update_data(comment="—")
    await message.answer(
        "📋 <b>Проверьте заявку:</b>\n\n"
        f"🏠 {data['street']}, {data['house']}\n"
        f"📐 Этаж: {data['floor']}\n"
        f"🚪 Квартира: {data['apartment']}\n"
        f"🛠 Услуга: {data['service']}\n"
        f"👤 Имя: {data['name']}\n"
        f"📞 Телефон: {data['phone']}\n"
        f"💬 Комментарий: —\n\n"
        "Всё верно?",
        reply_markup=confirm_kb(),
    )
    await state.set_state(OrderForm.confirm)

# ---------- Подтверждение ----------
@dp.callback_query(OrderForm.confirm, F.data.startswith("confirm:"))
async def on_confirm(cb: CallbackQuery, state: FSMContext):
    action = cb.data.split(":")[1]
    if action == "yes":
        data = await state.get_data()
        oid = save_order(
            cb.from_user.id,
            cb.from_user.username or "",
            data["name"],
            data["phone"],
            data["street"],
            data["house"],
            data["floor"],
            data["apartment"],
            data["service"],
            data.get("comment", "—"),
        )
        await cb.answer("Заявка принята ✅")
        await cb.message.edit_text(
            f"✅ <b>Заявка №{oid} принята!</b>\n\n"
            f"🏠 {data['street']}, {data['house']}\n"
            f"📐 Этаж: {data['floor']}\n"
            f"🚪 Квартира: {data['apartment']}\n"
            f"🛠 Услуга: {data['service']}\n"
            f"👤 Имя: {data['name']}\n"
            f"📞 Телефон: {data['phone']}\n"
            f"💬 Комментарий: {data.get('comment', '—')}\n\n"
            "Мастер свяжется с вами 🚀"
        )
        if ADMIN_ID:
            try:
                await bot.send_message(
                    ADMIN_ID,
                    f"🔔 <b>Новая заявка №{oid}</b>\n\n"
                    f"👤 {data['name']} (@{cb.from_user.username or '—'})\n"
                    f"📞 {data['phone']}\n"
                    f"🏠 {data['street']}, {data['house']}, "
                    f"эт. {data['floor']}, кв. {data['apartment']}\n"
                    f"🛠 {data['service']}\n"
                    f"💬 {data.get('comment', '—')}",
                )
            except Exception as e:
                logging.warning(f"Не удалось уведомить админа: {e}")
        await state.clear()
    else:
        await cb.answer("Начинаем заново 🔄")
        await cb.message.edit_text(
            "👇 <b>Выберите улицу:</b>",
            reply_markup=streets_kb(),
        )
        await state.set_state(OrderForm.street)

# ---------- Назад ----------
@dp.callback_query(F.data == "back:street")
async def back_street(cb: CallbackQuery, state: FSMContext):
    await cb.answer()
    await cb.message.edit_text(
        "👇 <b>Выберите улицу:</b>",
        reply_markup=streets_kb(),
    )
    await state.set_state(OrderForm.street)

@dp.callback_query(F.data == "back:house")
async def back_house(cb: CallbackQuery, state: FSMContext):
    data = await state.get_data()
    await cb.answer()
    await cb.message.edit_text(
        f"🏠 Улица: <b>{data['street']}</b>\n\nВыберите дом:",
        reply_markup=houses_kb(data["street"]),
    )
    await state.set_state(OrderForm.house)

# ---------- /cancel ----------
@dp.message(Command("cancel"))
async def cmd_cancel(message: Message, state: FSMContext):
    await state.clear()
    await message.answer(
        "❌ Отменено. /start — заново.",
        reply_markup=ReplyKeyboardRemove(),
    )

# ---------- Веб-сервер ----------
async def health(request):
    return web.Response(text="OK")

async def start_web():
    app = web.Application()
    app.router.add_get("/", health)
    runner = web.AppRunner(app)
    await runner.setup()
    port = int(os.getenv("PORT", "8080"))
    site = web.TCPSite(runner, "0.0.0.0", port)
    await site.start()

# ---------- Self-ping ----------
async def self_ping():
    url = os.getenv("RENDER_EXTERNAL_URL") or "https://ry-bot-3.onrender.com"
    while True:
        await asyncio.sleep(600)
        try:
            async with aiohttp.ClientSession() as session:
                async with session.get(url, timeout=10) as resp:
                    logging.info(f"Self-ping {url} -> {resp.status}")
        except Exception as e:
            logging.warning(f"Self-ping failed: {e}")

# ---------- Запуск ----------
async def main():
    init_db()
    asyncio.create_task(start_web())
    asyncio.create_task(self_ping())
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())
