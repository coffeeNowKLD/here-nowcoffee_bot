import asyncio
import logging
import os

from aiogram import Bot, Dispatcher, Router, F
from aiogram.filters import Command
from aiogram.types import (
    Message,
    CallbackQuery,
    InlineKeyboardMarkup,
    InlineKeyboardButton,
    BufferedInputFile,
)
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode

import qrcode
from io import BytesIO

# ============================================================
#  НАСТРОЙКИ
# ============================================================

# Токен берём из переменной окружения BOT_TOKEN.
# Если её нет — используется значение ниже (замените на свой).
BOT_TOKEN = os.getenv("BOT_TOKEN", "9228180703:AAFyjHxg-K_6KZBSIThp7OqvKp393mqt4w8")

# ID администраторов (кому приходят отзывы/заявки). Впишите свой Telegram ID.
ADMIN_IDS = [int(x) for x in os.getenv("ADMIN_IDS", "0").split(",") if x.strip().isdigit()]

# Информация о кофейне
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

# ⚠️ ВАЖНО: подключаем роутер к диспетчеру.
# Без этой строки все хендлеры ниже не работают (Update is not handled).
dp.include_router(router)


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


def staff_kb() -> InlineKeyboardMarkup:
    rows = [[InlineKeyboardButton(text=f"☕ {name}", callback_data=f"staff:{name}")] for name in STAFF]
    rows.append([InlineKeyboardButton(text="⬅️ Назад", callback_data="back")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


# ============================================================
#  QR-КОД
# ============================================================
def make_qr_png(data: str) -> bytes:
    qr = qrcode.QRCode(version=None, box_size=10, border=2)
    qr.add_data(data)
    qr.make(fit=True)
    img = qr.make_image(fill_color="black", back_color="white")
    buf = BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


# ============================================================
#  ХЕНДЛЕРЫ
# ============================================================
@router.message(Command("start"))
async def cmd_start(message: Message):
    text = (
        f"☕ <b>{SHOP_NAME}</b>\n\n"
        f"📍 {SHOP_ADDRESS}\n"
        f"🕐 {SHOP_HOURS}\n\n"
        "Мы рады видеть вас! Выберите действие ниже 👇"
    )
    await message.answer(text, reply_markup=main_menu())


@router.message(Command("qr"))
async def cmd_qr(message: Message):
    png = make_qr_png(YANDEX_REVIEW_URL)
    photo = BufferedInputFile(png, filename="review_qr.png")
    await message.answer_photo(
        photo,
        caption="📱 Наведите камеру, чтобы открыть страницу отзывов и оставить оценку ⭐",
    )


@router.message(Command("help"))
async def cmd_help(message: Message):
    await message.answer(
        "Доступные команды:\n"
        "/start — главное меню\n"
        "/qr — QR-код для отзыва\n"
        "/help — помощь"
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
    png = make_qr_png(YANDEX_REVIEW_URL)
    photo = BufferedInputFile(png, filename="review_qr.png")
    await call.message.answer_photo(
        photo,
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
    # Уведомляем админов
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
    await call.message.edit_text(
        f"☕ <b>{SHOP_NAME}</b>\n\nВыберите действие 👇",
        reply_markup=main_menu(),
    )
    await call.answer()


# ============================================================
#  ЗАПУСК
# ============================================================
async def main():
    logger.info("Бот запускается...")
    # Удаляем вебхук и сбрасываем старые апдейты, чтобы не было конфликтов
    await bot.delete_webhook(drop_pending_updates=True)
    logger.info("Start polling")
    await dp.start_polling(bot)


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except (KeyboardInterrupt, SystemExit):
        logger.info("Бот остановлен")
