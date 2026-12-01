import asyncio
import logging
import os

from aiogram import Bot, Dispatcher, Router, F
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import (
    Message,
    CallbackQuery,
    InlineKeyboardMarkup,
    InlineKeyboardButton,
)

# ==================== НАСТРОЙКИ ====================
# Токен берётся из переменных окружения Bothost.
# Если задаёте прямо здесь — впишите строку в кавычках.
BOT_TOKEN = os.getenv("BOT_TOKEN", "ВСТАВЬТЕ_СЮДА_ТОКЕН")

# ID администраторов, которым приходят отзывы (через запятую)
ADMIN_IDS = [
    int(x)
    for x in os.getenv("ADMIN_IDS", "1199003423,1314638582").split(",")
    if x.strip().lstrip("-").isdigit()
]

# Данные кофейни
SHOP_NAME = "Здесь&Сейчас Кофе"
SHOP_ADDRESS = "г. Калининград"
SHOP_HOURS = "Ежедневно 08:00 – 22:00"

# Список сотрудников
STAFF = ["Артем", "Надя"]

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
)

router = Router()


# ==================== СОСТОЯНИЯ ====================
class Form(StatesGroup):
    staff_rating = State()      # выбор оценки сотрудника
    staff_comment = State()     # комментарий о сотруднике
    shop_rating = State()       # оценка кофейни
    shop_comment = State()      # комментарий о кофейне


# ==================== КЛАВИАТУРЫ ====================
def main_menu() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="⭐ Оценить сотрудника", callback_data="staff_start")],
            [InlineKeyboardButton(text="📝 Оставить отзыв о кофейне", callback_data="shop_start")],
            [InlineKeyboardButton(text="ℹ️ О кофейне", callback_data="about")],
        ]
    )


def staff_menu() -> InlineKeyboardMarkup:
    rows = [
        [InlineKeyboardButton(text=f"👤 {name}", callback_data=f"staff:{name}")]
        for name in STAFF
    ]
    return InlineKeyboardMarkup(inline_keyboard=rows)


def rating_menu(prefix: str) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="1 ⭐", callback_data=f"{prefix}:1"),
                InlineKeyboardButton(text="2 ⭐", callback_data=f"{prefix}:2"),
                InlineKeyboardButton(text="3 ⭐", callback_data=f"{prefix}:3"),
            ],
            [
                InlineKeyboardButton(text="4 ⭐", callback_data=f"{prefix}:4"),
                InlineKeyboardButton(text="5 ⭐", callback_data=f"{prefix}:5"),
            ],
        ]
    )


def skip_menu(prefix: str) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="⏭ Пропустить комментарий", callback_data=f"{prefix}:skip")],
        ]
    )


def menu_text() -> str:
    return (
        f"☕️ <b>{SHOP_NAME}</b>\n\n"
        "Мы рады видеть вас! Выберите действие ниже 👇"
    )


# ==================== ХЕНДЛЕРЫ ====================
@router.message()
async def any_message(message: Message, state: FSMContext):
    """Любое сообщение (без активного диалога) показывает главное меню."""
    current = await state.get_state()
    if current is not None:
        return  # идёт заполнение отзыва — не мешаем
    await message.answer(menu_text(), reply_markup=main_menu())


@router.callback_query(F.data == "about")
async def about(call: CallbackQuery):
    await call.message.answer(
        f"☕️ <b>{SHOP_NAME}</b>\n\n"
        f"📍 {SHOP_ADDRESS}\n"
        f"🕐 {SHOP_HOURS}\n\n"
        "Спасибо, что выбираете нас! 💛"
    )
    await call.answer()


# ---------- Оценка сотрудника ----------
@router.callback_query(F.data == "staff_start")
async def staff_start(call: CallbackQuery, state: FSMContext):
    await state.set_state(Form.staff_rating)
    await call.message.answer("Выберите сотрудника, которого хотите оценить 👇", reply_markup=staff_menu())
    await call.answer()


@router.callback_query(Form.staff_rating, F.data.startswith("staff:"))
async def staff_chosen(call: CallbackQuery, state: FSMContext):
    name = call.data.split(":", 1)[1]
    await state.update_data(staff=name)
    await call.message.answer(
        f"Вы выбрали: <b>{name}</b>\n\nПоставьте оценку 👇",
        reply_markup=rating_menu("srate"),
    )
    await call.answer()


@router.callback_query(Form.staff_rating, F.data.startswith("srate:"))
async def staff_rate(call: CallbackQuery, state: FSMContext):
    score = call.data.split(":", 1)[1]
    await state.update_data(rating=score)
    await state.set_state(Form.staff_comment)
    await call.message.answer(
        "Спасибо! Хотите добавить комментарий? Напишите его сообщением или пропустите 👇",
        reply_markup=skip_menu("scom"),
    )
    await call.answer()


@router.callback_query(Form.staff_comment, F.data == "scom:skip")
async def staff_skip(call: CallbackQuery, state: FSMContext):
    data = await state.get_data()
    await send_staff_review(call.bot, data, comment="—")
    await state.clear()
    await call.message.answer("Спасибо за отзыв! 💛", reply_markup=main_menu())
    await call.answer()


@router.message(Form.staff_comment)
async def staff_comment(message: Message, state: FSMContext):
    data = await state.get_data()
    await send_staff_review(message.bot, data, comment=message.text)
    await state.clear()
    await message.answer("Спасибо за отзыв! 💛", reply_markup=main_menu())


# ---------- Отзыв о кофейне ----------
@router.callback_query(F.data == "shop_start")
async def shop_start(call: CallbackQuery, state: FSMContext):
    await state.set_state(Form.shop_rating)
    await call.message.answer("Оцените кофейню 👇", reply_markup=rating_menu("crate"))
    await call.answer()


@router.callback_query(Form.shop_rating, F.data.startswith("crate:"))
async def shop_rate(call: CallbackQuery, state: FSMContext):
    score = call.data.split(":", 1)[1]
    await state.update_data(rating=score)
    await state.set_state(Form.shop_comment)
    await call.message.answer(
        "Спасибо! Хотите добавить комментарий? Напишите его сообщением или пропустите 👇",
        reply_markup=skip_menu("ccom"),
    )
    await call.answer()


@router.callback_query(Form.shop_comment, F.data == "ccom:skip")
async def shop_skip(call: CallbackQuery, state: FSMContext):
    data = await state.get_data()
    await send_shop_review(call.bot, data, call.from_user, comment="—")
    await state.clear()
    await call.message.answer("Спасибо за отзыв! 💛", reply_markup=main_menu())
    await call.answer()


@router.message(Form.shop_comment)
async def shop_comment(message: Message, state: FSMContext):
    data = await state.get_data()
    await send_shop_review(message.bot, data, message.from_user, comment=message.text)
    await state.clear()
    await message.answer("Спасибо за отзыв! 💛", reply_markup=main_menu())


# ==================== ОТПРАВКА АДМИНАМ ====================
async def send_staff_review(bot: Bot, data: dict, comment: str):
    text = (
        "⭐️ <b>Новый отзыв о сотруднике</b>\n\n"
        f"👤 Сотрудник: <b>{data.get('staff', '—')}</b>\n"
        f"🌟 Оценка: {data.get('rating', '—')}/5\n"
        f"💬 Комментарий: {comment}"
    )
    await _broadcast(bot, text)


async def send_shop_review(bot: Bot, data: dict, user, comment: str):
    username = f"@{user.username}" if user.username else "—"
    text = (
        "📝 <b>Новый отзыв о кофейне</b>\n\n"
        f"🌟 Оценка: {data.get('rating', '—')}/5\n"
        f"💬 Комментарий: {comment}\n\n"
        f"👤 От: {user.full_name} ({username})"
    )
    await _broadcast(bot, text)


async def _broadcast(bot: Bot, text: str):
    for admin_id in ADMIN_IDS:
        try:
            await bot.send_message(admin_id, text)
        except Exception as e:
            logging.warning("Не удалось отправить отзыв %s: %s", admin_id, e)


# ==================== ЗАПУСК ====================
async def main():
    bot = Bot(
        token=BOT_TOKEN,
        default=DefaultBotProperties(parse_mode=ParseMode.HTML),
    )
    dp = Dispatcher()
    dp.include_router(router)

    logging.info("Бот запускается...")
    logging.info("Администраторы: %s", ADMIN_IDS)
    await bot.delete_webhook(drop_pending_updates=True)
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
