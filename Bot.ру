import asyncio
import logging
import os

from aiogram import Bot, Dispatcher, F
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
from aiogram.enums import ParseMode

from db import init_db, save_order
from addresses import ADDRESSES, FLOORS

BOT_TOKEN = os.getenv("BOT_TOKEN")
if not BOT_TOKEN:
    raise RuntimeError("Не задана переменная окружения BOT_TOKEN")

ADMIN_ID = int(os.getenv("ADMIN_ID", "0"))

logging.basicConfig(level=logging.INFO)

bot = Bot(token=BOT_TOKEN, parse_mode=ParseMode.HTML)
dp = Dispatcher()

SERVICES = [
    "🔧 Сантехника (кран, трубы, унитаз)",
    "⚡ Электрика (розетки, проводка)",
    "🔨 Мелкий ремонт (полки, двери)",
    "❄️ Кондиционеры",
    "🧱 Плитка / отделка",
    "🚪 Сборка мебели",
]


def streets_kb() -> InlineKeyboardMarkup:
    streets = list(ADDRESSES.keys())
    rows = []
    for i in range(0, len(streets), 2):
        row = [
            InlineKeyboardButton(text=s, callback_data=f"street:{s}")
            for s in streets[i:i + 2]
        ]
        rows.append(row)
    return InlineKeyboardMarkup(inline_keyboard=rows)


def houses_kb(street: str) -> InlineKeyboardMarkup:
    houses = ADDRESSES[street]
    rows = []
    for i in range(0, len(houses), 2):
        row = [
            InlineKeyboardButton(text=h, callback_data=f"house:{h}")
            for h in houses[i:i + 2]
        ]
        rows.append(row)
    rows.append([InlineKeyboardButton(text="⬅️ Назад", callback_data="back:street")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def floors_kb() -> InlineKeyboardMarkup:
    rows = []
    for i in range(0, len(FLOORS), 4):
        row = [
            InlineKeyboardButton(text=f, callback_data=f"floor:{f}")
            for f in FLOORS[i:i + 4]
        ]
        rows.append(row)
    rows.append([InlineKeyboardButton(text="⬅️ Назад", callback_data="back:house")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def services_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text=s, callback_data=f"svc:{i}")]
            for i, s in enumerate(SERVICES)
        ]
    )


def confirm_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="✅ Да", callback_data="confirm:yes"),
                InlineKeyboardButton(text="❌ Нет", callback_data="confirm:no"),
            ]
        ]
    )


class OrderForm(StatesGroup):
    street = State()
    house = State()
    floor = State()
    apartment = State()
    service = State()
    confirm = State()


@dp.message(Command("start"))
async def cmd_start(message: Message, state: FSMContext):
    await state.clear()
    await message.answer(
        "👋 <b>Привет! Это «Почини.ру»</b> — сервис вызова мастера на дом.\n\n"
        "🛠 <b>Что мы делаем:</b>\n"
        "• Сантехника, электрика, мелкий ремонт\n"
        "• Кондиционеры, плитка, сборка мебели\n\n"
        "📅 <b>Как это работает:</b>\n"
        "1. Выбираете адрес\n"
        "2. Указываете дом, этаж, квартиру\n"
        "3. Выбираете услугу\n"
        "4. Мастер приезжает\n\n"
        "👇 <b>Выберите улицу:</b>",
        reply_markup=streets_kb(),
    )
    await state.set_state(OrderForm.street)


@dp.callback_query(OrderForm.street, F.data.startswith("street:"))
async def on_street(callback: CallbackQuery, state: FSMContext):
    street = callback.data.split(":", 1)[1]
    await state.update_data(street=street)
    await callback.answer()
    await callback.message.edit_text(
        f"🏠 Улица: <b>{street}</b>\n\nВыберите дом:",
        reply_markup=houses_kb(street),
    )
    await state.set_state(OrderForm.house)


@dp.callback_query(OrderForm.house, F.data.startswith("house:"))
async def on_house(callback: CallbackQuery, state: FSMContext):
    house = callback.data.split(":", 1)[1]
    data = await state.get_data()
    await state.update_data(house=house)
    await callback.answer()
    await callback.message.edit_text(
        f"🏠 {data['street']}, <b>{house}</b>\n\nВыберите этаж:",
        reply_markup=floors_kb(),
    )
    await state.set_state(OrderForm.floor)


@dp.callback_query(OrderForm.floor, F.data.startswith("floor:"))
async def on_floor(callback: CallbackQuery, state: FSMContext):
    floor = callback.data.split(":", 1)[1]
    data = await state.get_data()
    await state.update_data(floor=floor)
    await callback.answer()
    await callback.message.edit_text(
        f"🏠 {data['street']}, {data['house']}, этаж <b>{floor}</b>\n\n"
        "✍️ Напишите номер квартиры:"
    )
    await state.set_state(OrderForm.apartment)


@dp.message(OrderForm.apartment, F.text)
async def on_apartment(message: Message, state: FSMContext):
    apartment = message.text.strip()
    if not apartment.isdigit() or not (1 <= int(apartment) <= 1000):
        await message.answer("🤔 Введите номер квартиры цифрами (например: 15):")
        return

    data = await state.get_data()
    await state.update_data(apartment=apartment)

    await message.answer(
        f"🏠 <b>Адрес:</b>\n"
        f"{data['street']}, {data['house']}, "
        f"этаж {data['floor']}, кв. {apartment}\n\n"
        "Теперь выберите услугу 👇",
        reply_markup=services_kb(),
    )
    await state.set_state(OrderForm.service)


@dp.callback_query(OrderForm.service, F.data.startswith("svc:"))
async def on_service(callback: CallbackQuery, state: FSMContext):
    idx = int(callback.data.split(":")[1])
    service = SERVICES[idx]
    data = await state.get_data()

    await state.update_data(service=service)
    await callback.answer("Услуга выбрана ✅")

    await callback.message.edit_text(
        "📋 <b>Проверьте заявку:</b>\n\n"
        f"🏠 {data['street']}, {data['house']}\n"
        f"📐 Этаж: {data['floor']}\n"
        f"🚪 Квартира: {data['apartment']}\n"
        f"🛠 Услуга: {service}\n\n"
        "Всё верно?",
        reply_markup=confirm_kb(),
    )
    await state.set_state(OrderForm.confirm)


@dp.callback_query(OrderForm.confirm, F.data.startswith("confirm:"))
async def on_confirm(callback: CallbackQuery, state: FSMContext):
    action = callback.data.split(":")[1]

    if action == "yes":
        data = await state.get_data()
        order_id = await save_order(
            user_id=callback.from_user.id,
            username=callback.from_user.username or "",
            street=data["street"],
            house=data["house"],
            floor=data["floor"],
            apartment=data["apartment"],
            service=data["service"],
        )

        await callback.answer("Заявка принята ✅")
        await callback.message.edit_text(
            f"✅ <b>Заявка №{order_id} принята!</b>\n\n"
            f"🏠 {data['street']}, {data['house']}\n"
            f"📐 Этаж: {data['floor']}\n"
            f"🚪 Квартира: {data['apartment']}\n"
            f"🛠 Услуга: {data['service']}\n\n"
            "Мастер свяжется с вами в ближайшее время. 🚀"
        )

        if ADMIN_ID:
            try:
                await bot.send_message(
                    ADMIN_ID,
                    f"🔔 <b>Новая заявка №{order_id}</b>\n\n"
                    f"👤 {callback.from_user.full_name} "
                    f"(@{callback.from_user.username or '—'})\n"
                    f"🏠 {data['street']}, {data['house']}\n"
                    f"📐 Этаж: {data['floor']}\n"
                    f"🚪 Квартира: {data['apartment']}\n"
                    f"🛠 Услуга: {data['service']}",
                )
            except Exception as e:
                logging.warning(f"Не удалось уведомить админа: {e}")

        await state.clear()

    else:
        await callback.answer("Начинаем заново 🔄")
        await callback.message.edit_text(
            "Хорошо, начнём заново.\n\n👇 <b>Выберите улицу:</b>",
            reply_markup=streets_kb(),
        )
        await state.set_state(OrderForm.street)


@dp.callback_query(F.data == "back:street")
async def back_street(callback: CallbackQuery, state: FSMContext):
    await callback.answer()
    await callback.message.edit_text(
        "👇 <b>Выберите улицу:</b>",
        reply_markup=streets_kb(),
    )
    await state.set_state(OrderForm.street)


@dp.callback_query(F.data == "back:house")
async def back_house(callback: CallbackQuery, state: FSMContext):
    data = await state.get_data()
    await callback.answer()
    await callback.message.edit_text(
        f"🏠 Улица: <b>{data['street']}</b>\n\nВыберите дом:",
        reply_markup=houses_kb(data["street"]),
    )
    await state.set_state(OrderForm.house)


@dp.message(Command("cancel"))
async def cmd_cancel(message: Message, state: FSMContext):
    await state.clear()
    await message.answer(
        "❌ Заявка отменена. Напишите /start, чтобы начать заново.",
        reply_markup=ReplyKeyboardRemove(),
    )


async def main():
    await init_db()
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
