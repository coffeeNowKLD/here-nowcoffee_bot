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
    BotCommand,
    MenuButtonCommands,
)
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode

# ============================================================
#  НАСТРОЙКИ
# ============================================================

BOT_TOKEN = os.getenv("BOT_TOKEN", "9228180703:AAFyjHxg-K_6KZBSIThp7OqvKp393mqt4w8")

# ID администраторов (кому приходят отзывы). Впишите свой Telegram ID.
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
#  СОСТОЯНИЯ (для ввода комментария)
# ============================================================
class ReviewSG(StatesGroup):
    waiting_comment = State()


# ============================================================
#  КЛАВИАТУРЫ
# ============================================================
def main_menu() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="⭐ Оценить сотрудника", callback_data="rate_staff")],
            [InlineKeyboardButton(text="📝 Оставить отзыв о кофейне", callback_data="review_shop")],
            [InlineKeyboardButton(text="ℹ️ О кофейне", callback_data="about")],
        ]
    )


def staff_kb() -> InlineKeyboardMarkup:
    rows = [
        [InlineKeyboardButton(text=f"☕ {name}", callback_data=f"staff:{name}")]
        for name in STAFF
    ]
    rows.append([InlineKeyboardButton(text="⬅️ Назад", callback_data="back")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def rating_kb(staff_name: str) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="1", callback_data=f"score:{staff_name}:1"),
                InlineKeyboardButton(text="2", callback_data=f"score:{staff_name}:2"),
                InlineKeyboardButton(text="3", callback_data=f"score:{staff_name}:3"),
                InlineKeyboardButton(text="4", callback_data=f"score:{staff_name}:4"),
                InlineKeyboardButton(text="5", callback_data=f"score:{staff_name}:5"),
            ],
            [InlineKeyboardButton(text="⬅️ Назад", callback_data="rate_staff")],
        ]
    )


def comment_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="⏭ Пропустить", callback_data="skip_comment")],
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

@router.message(Command("start"))
async def cmd_start(message: Message, state: FSMContext):
    await state.clear()
    await message.answer(WELCOME_TEXT, reply_markup=main_menu())


# --- Оценить сотрудника ---
@router.callback_query(F.data == "rate_staff")
async def cb_rate_staff(call: CallbackQuery, state: FSMContext):
    await state.clear()
    await call.message.edit_text(
        "Кого хотите оценить? Выберите сотрудника 👇",
        reply_markup=staff_kb(),
    )
    await call.answer()


@router.callback_query(F.data.startswith("staff:"))
async def cb_staff_chosen(call: CallbackQuery):
    staff_name = call.data.split(":", 1)[1]
    await call.message.edit_text(
        f"Оцените работу сотрудника <b>{staff_name}</b> от 1 до 5 ⭐:",
        reply_markup=rating_kb(staff_name),
    )
    await call.answer()


# --- Оценка выбрана → спрашиваем комментарий ---
@router.callback_query(F.data.startswith("score:"))
async def cb_score(call: CallbackQuery, state: FSMContext):
    _, staff_name, score = call.data.split(":")
    stars = "⭐" * int(score)

    # Сохраняем выбор в состоянии
    await state.update_data(staff=staff_name, score=score, stars=stars)
    await state.set_state(ReviewSG.waiting_comment)

    await call.message.edit_text(
        f"Вы поставили <b>{score}/5</b> {stars} сотруднику <b>{staff_name}</b>.\n\n"
        "Хотите написать, почему такая оценка? Это по желанию ✍️\n"
        "Напишите сообщение или нажмите «Пропустить».",
        reply_markup=comment_kb(),
    )
    await call.answer()


# --- Комментарий пропущен ---
@router.callback_query(F.data == "skip_comment")
async def cb_skip_comment(call: CallbackQuery, state: FSMContext):
    data = await state.get_data()
    await state.clear()
    await send_review_to_admins(call.from_user, data, comment=None)
    await call.message.edit_text(
        "Спасибо за оценку! 🙏\nБудем рады видеть вас снова ☕",
        reply_markup=InlineKeyboardMarkup(
            inline_keyboard=[[InlineKeyboardButton(text="⬅️ В меню", callback_data="back")]]
        ),
    )
    await call.answer("Спасибо!")


# --- Комментарий написан (текст в состоянии ожидания) ---
@router.message(ReviewSG.waiting_comment)
async def got_comment(message: Message, state: FSMContext):
    data = await state.get_data()
    await state.clear()
    await send_review_to_admins(message.from_user, data, comment=message.text)
    await message.answer(
        "Спасибо! Ваш отзыв отправлен 🙏\nБудем рады видеть вас снова ☕",
        reply_markup=InlineKeyboardMarkup(
            inline_keyboard=[[InlineKeyboardButton(text="⬅️ В меню", callback_data="back")]]
        ),
    )


async def send_review_to_admins(user, data: dict, comment: str | None):
    """Отправляет отзыв всем администраторам."""
    staff = data.get("staff", "—")
    score = data.get("score", "—")
    stars = data.get("stars", "")
    text = (
        "📊 <b>Новый отзыв о сотруднике</b>\n\n"
        f"👤 Сотрудник: <b>{staff}</b>\n"
        f"⭐ Оценка: {stars} ({score}/5)\n"
    )
    if comment:
        text += f"\n💬 Комментарий:\n{comment}\n"
    text += f"\n🙋 От: {user.full_name} (@{user.username or '—'})"

    for admin_id in ADMIN_IDS:
        try:
            await bot.send_message(admin_id, text)
        except Exception as e:
            logger.warning(f"Не удалось уведомить админа {admin_id}: {e}")


# --- Отзыв о кофейне (ссылка на Яндекс) ---
@router.callback_query(F.data == "review_shop")
async def cb_review_shop(call: CallbackQuery):
    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="⭐ Открыть отзывы в Яндекс.Картах", url=YANDEX_REVIEW_URL)],
            [InlineKeyboardButton(text="⬅️ Назад", callback_data="back")],
        ]
    )
    await call.message.edit_text(
        "Спасибо, что хотите оставить отзыв о кофейне! 🙏\nНажмите кнопку ниже:",
        reply_markup=kb,
    )
    await call.answer()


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
async def cb_back(call: CallbackQuery, state: FSMContext):
    await state.clear()
    await call.message.edit_text(WELCOME_TEXT, reply_markup=main_menu())
    await call.answer()


# --- Любое сообщение вне сценария → показываем меню ---
@router.message()
async def any_message(message: Message, state: FSMContext):
    await state.clear()
    await message.answer(WELCOME_TEXT, reply_markup=main_menu())


# ============================================================
#  ЗАПУСК
# ============================================================
async def set_commands():
    await bot.set_my_commands(
        [BotCommand(command="start", description="☕ Меню")]
    )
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
