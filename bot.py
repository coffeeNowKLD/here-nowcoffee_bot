import asyncio
import logging
import os
from urllib.parse import quote

from aiogram import Bot, Dispatcher, Router, F
from aiogram.filters import Command
from aiogram.types import (
    Message,
    CallbackQuery,
    InlineKeyboardMarkup,
    InlineKeyboardButton,
    BotCommand,
    MenuButtonCommands,
)
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode

# ============================================================
#  НАСТРОЙКИ
# ============================================================

BOT_TOKEN = os.getenv("BOT_TOKEN", "9228180703:AAFyjHxg-K_6KZBSIThp7OqvKp393mqt4w8")
ADMIN_IDS = [int(x) for x in os.getenv("ADMIN_IDS", "0").split(",") if x.strip().isdigit()]

SHOP_NAME = "Здесь&Сейчас Кофе"
SHOP_ADDRESS = "г. Калининград"          # уточните адрес
SHOP_HOURS = "Ежедневно 08:00 – 22:00"   # уточните часы
YANDEX_REVIEW_URL = "https://yandex.ru/maps/org/zdes_i_seychas_kofe/"  # ссылка на отзывы
STAFF = ["Артем", "Надя"]

# ============================================================
#  ЛОГИ
# ============================================================
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
)
logger = logging.getLogger(__name__)

# ============================================================
#  БОТ, ДИСПЕТЧЕР, РОУТЕР
# ============================================================
bot = Bot(token=BOT_TOKEN, default=DefaultBotProperties(parse_mode=ParseMode.HTML))
dp = Dispatcher()
router = Router()
dp.include_router(router)


# ============================================================
#  QR-КОД (без сторонних библиотек — через внешний сервис)
# ============================================================
def qr_image_url(data: str) -> str:
    return f"https://api.qrserver.com/v1/create-qr-code/?size=500x500&data={quote(data)}"


# ============================================================
#  КЛАВИАТУРЫ
# ============================================================
def main_menu() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="⭐ Оставить отзыв", callback_data="review")],
            [InlineKeyboardButton(text="📱 QR-код для отзыва", callback_data="qr")],
            [InlineKeyboardButton(text="⭐ Оценить визит", callback_data="rate")],
            [InlineKeyboardButton(text="ℹ️ О кофейне", callback_data="about")],
        ]
    )


def rating_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="1", callback_data="score:1"),
                InlineKeyboardButton(text="2", callback_data="score:2"),
                InlineKeyboardButton(text="3", callback_data="score:3"),
                InlineKeyboardButton(text="4", callback_data="score:4"),
                InlineKeyboardButton(text="5", callback_data="score:5"),
            ],
            [InlineKeyboardButton(text="⬅️ Назад", callback_data="back")],
        ]
    )


WELCOME_TEXT = (
    f"☕ <b>{SHOP_NAME}</b>\n\n"
    f"📍 {SHOP_ADDRESS}\n"
    f"🕐 {SHOP_HOURS}\n\n"
    "Мы рады видеть вас! Выберите действие ниже 👇"
)


# ============================================================
#  ХЕНДЛЕРЫ
# ============================================================

# /start — показываем меню
@router.message(Command("start"))
async def cmd_start(message: Message):
    await message.answer(WELCOME_TEXT, reply_markup=main_menu())


# /qr — сразу QR-код
@router.message(Command("qr"))
async def cmd_qr(message: Message):
    await message.answer_photo(
        qr_image_url(YANDEX_REVIEW_URL),
        caption="📱 Наведите камеру, чтобы открыть страницу отзывов и оставить оценку ⭐",
    )


@router.callback_query(F.data == "review")
async def cb_review(call: CallbackQuery):
    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="⭐ Открыть отзывы в Яндекс.Картах", url=YANDEX_REVIEW_URL)],
            [InlineKeyboardButton(text="⬅️ Назад", callback_data="back")],
        ]
    )
    await call.message.edit_text(
        "Спасибо, что хотите оставить отзыв! 🙏\nНажмите кнопку ниже:",
        reply_markup=kb,
    )
    await call.answer()


@router.callback_query(F.data == "qr")
async def cb_qr(call: CallbackQuery):
    await call.message.answer_photo(
        qr_image_url(YANDEX_REVIEW_URL),
        caption="📱 Наведите камеру, чтобы оставить отзыв ⭐",
    )
    await call.answer()


@router.callback_query(F.data == "rate")
async def cb_rate(call: CallbackQuery):
    await call.message.edit_text(
        "Оцените ваш визит от 1 до 5 ⭐:",
        reply_markup=rating_kb(),
    )
    await call.answer()


@router.callback_query(F.data.startswith("score:"))
async def cb_score(call: CallbackQuery):
    score = call.data.split(":")[1]
    stars = "⭐" * int(score)
    for admin_id in ADMIN_IDS:
        try:
            await bot.send_message(
                admin_id,
                f"📊 Новая оценка: {stars} ({score}/5)\n"
                f"От: {call.from_user.full_name} (@{call.from_user.username or '—'})",
            )
        except Exception as e:
            logger.warning(f"Не удалось уведомить админа {admin_id}: {e}")

    await call.message.edit_text(
        f"Спасибо за оценку! {stars}\nБудем рады видеть вас снова ☕",
        reply_markup=InlineKeyboardMarkup(
            inline_keyboard=[[InlineKeyboardButton(text="⬅️ В меню", callback_data="back")]]
        ),
    )
    await call.answer("Спасибо!")


@router.callback_query(F.data == "about")
async def cb_about(call: CallbackQuery):
    staff = ", ".join(STAFF)
    await call.message.edit_text(
        f"☕ <b>{SHOP_NAME}</b>\n\n"
        f"📍 {SHOP_ADDRESS}\n"
        f"🕐 {SHOP_HOURS}\n\n"
        f"👥 Наша команда: {staff}\n\n"
        "Спасибо, что выбираете нас! ❤️",
        reply_markup=InlineKeyboardMarkup(
            inline_keyboard=[[InlineKeyboardButton(text="⬅️ Назад", callback_data="back")]]
        ),
    )
    await call.answer()


@router.callback_query(F.data == "back")
async def cb_back(call: CallbackQuery):
    await call.message.edit_text(WELCOME_TEXT, reply_markup=main_menu())
    await call.answer()


# ============================================================
#  ЛЮБОЕ СООБЩЕНИЕ — сразу показываем меню
#  (чтобы клиенту НЕ нужно было писать /start)
# ============================================================
@router.message()
async def any_message(message: Message):
    await message.answer(WELCOME_TEXT, reply_markup=main_menu())


# ============================================================
#  ЗАПУСК
# ============================================================
async def set_commands():
    """Кнопка «Меню» у поля ввода — клиент тапает и видит действия."""
    await bot.set_my_commands(
        [
            BotCommand(command="start", description="☕ Меню"),
            BotCommand(command="qr", description="📱 QR-код для отзыва"),
        ]
    )
    # Кнопка «Меню» слева от поля ввода
    await bot.set_chat_menu_button(menu_button=MenuButtonCommands())


async def main():
    logger.info("Бот запускается...")
    await bot.delete_webhook(drop_pending_updates=True)
    await set_commands()
    logger.info("Start polling")
    await dp.start_polling(bot)


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except (KeyboardInterrupt, SystemExit):
        logger.info("Бот остановлен")
