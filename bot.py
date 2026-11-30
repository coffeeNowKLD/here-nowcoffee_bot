import asyncio
import os
from datetime import datetime
from aiogram import Bot, Dispatcher, F
from aiogram.filters import CommandStart
from aiogram.types import Message, CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.fsm.storage.memory import MemoryStorage

# ===== НАСТРОЙКИ =====
# TOKEN и OWNER_ID задаются в переменных окружения хостинга
TOKEN = os.getenv("TOKEN")
OWNER_ID = int(os.getenv("OWNER_ID", "0"))
REVIEW_URL = "https://yandex.ru/maps/org/kofe_seychas/92180884721/reviews/"
PROMO = "СПАСИБО10"  # промокод на скидку
SHOP_NAME = "Кофе Сейчас"
# =====================

CATEGORIES = {
    "coffee": "☕ Кофе и еда",
    "place": "🏠 Кофейня (чистота, атмосфера)",
    "staff": "👤 Сотрудник и обслуживание",
}

HINTS = {
    "coffee": "Что именно не так: вкус, температура, долго ждали, цена?",
    "place": "Что не понравилось: чистота, музыка, холодно/жарко, мало мест?",
    "staff": "Что не так в обслуживании: вежливость, скорость, ошибки в заказе?",
}


class Form(StatesGroup):
    text = State()


dp = Dispatcher(storage=MemoryStorage())


def category_kb():
    rows = [[InlineKeyboardButton(text=name, callback_data=f"c:{key}")]
            for key, name in CATEGORIES.items()]
    return InlineKeyboardMarkup(inline_keyboard=rows)


def stars_kb(cat):
    row = [InlineKeyboardButton(text=f"{i} ⭐", callback_data=f"r:{cat}:{i}") for i in range(1, 6)]
    return InlineKeyboardMarkup(inline_keyboard=[row])


def after_kb(with_link):
    rows = []
    if with_link:
        rows.append([InlineKeyboardButton(text="Оставить отзыв на Картах", url=REVIEW_URL)])
    rows.append([InlineKeyboardButton(text="Оценить что-то ещё", callback_data="again")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


@dp.message(CommandStart())
async def start(m: Message, state: FSMContext):
    await state.clear()
    await m.answer(
        f"Здравствуйте! 👋 Это кофейня «{SHOP_NAME}».\n"
        "Помогите нам стать лучше. Что хотите оценить?",
        reply_markup=category_kb(),
    )


@dp.callback_query(F.data == "again")
async def again(c: CallbackQuery, state: FSMContext):
    await state.clear()
    await c.message.answer("Что хотите оценить?", reply_markup=category_kb())
    await c.answer()


@dp.callback_query(F.data.startswith("c:"))
async def choose_category(c: CallbackQuery):
    cat = c.data[2:]
    await c.message.answer(f"{CATEGORIES[cat]}\nПоставьте оценку:", reply_markup=stars_kb(cat))
    await c.answer()


@dp.callback_query(F.data.startswith("r:"))
async def rate(c: CallbackQuery, state: FSMContext):
    _, cat, r = c.data.split(":")
    rating = int(r)
    who = c.from_user.full_name
    now = datetime.now().strftime("%d.%m %H:%M")

    if rating >= 4:
        await c.message.answer(
            f"Спасибо за оценку {rating}/5! 🙌\n"
            f"Будем рады отзыву на картах, это очень помогает.\n"
            f"Ваш промокод на скидку: {PROMO}",
            reply_markup=after_kb(True),
        )
        await c.bot.send_message(OWNER_ID, f"✅ {CATEGORIES[cat]}: {rating}/5\n{who}, {now}")
    else:
        await state.set_state(Form.text)
        await state.update_data(rating=rating, cat=cat)
        await c.message.answer(f"Нам жаль, что так вышло. 😔\n{HINTS[cat]}\nНапишите пару слов, мы исправим.")
    await c.answer()


@dp.message(Form.text)
async def got_text(m: Message, state: FSMContext):
    data = await state.get_data()
    who = f"@{m.from_user.username}" if m.from_user.username else m.from_user.full_name
    now = datetime.now().strftime("%d.%m %H:%M")
    await m.bot.send_message(
        OWNER_ID,
        f"⚠️ {CATEGORIES[data['cat']]}: {data['rating']}/5\n{who}, {now}\n\n{m.text}",
    )
    await state.clear()
    await m.answer(
        f"Спасибо, мы всё прочитаем. Промокод на следующий визит: {PROMO}",
        reply_markup=after_kb(False),
    )


async def main():
    bot = Bot(TOKEN)
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
