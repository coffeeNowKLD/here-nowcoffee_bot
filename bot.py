import asyncio
import logging
import os

from aiogram import Bot, Dispatcher, Router, F
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.exceptions import TelegramBadRequest
from aiogram.filters import CommandStart, StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import (
    Message,
    CallbackQuery,
    InlineKeyboardMarkup,
    InlineKeyboardButton,
)

# ==================== НАСТРОЙКИ ====================
BOT_TOKEN = os.getenv("BOT_TOKEN", "ВСТАВЬТЕ_СЮДА_ТОКЕН")

# ID администраторов, которым приходят отзывы (через запятую).
# ⚠️ Если репозиторий публичный — задавайте их только через переменную окружения,
# а дефолт оставьте пустым.
ADMIN_IDS = [
    int(x)
    for x in os.getenv("ADMIN_IDS", "1199003423,1314638582").split(",")
    if x.strip().lstrip("-").isdigit()
]

# Данные кофейни
SHOP_NAME = "Здесь&Сейчас Кофе"
SHOP_ADDRESS = "г. Калининград"
SHOP_HOURS = "Ежедневно 08:00 – 22:00"

# Ссылка на сайт кофейни
SHOP_SITE = "https://coffeenowkld.github.io/coffee"

# Список сотрудников
STAFF = ["Артем", "Надя"]

# ==================== МЕНЮ КОФЕЙНИ ====================
# ⚠️ ЭТО ПРИМЕР! Замените позиции и цены на свои.
# Формат: ("Название", "Описание.\n💰 Цена ₽")
MENU = {
    "coffee": {
        "title": "☕ Кофе",
        "items": [
            ("Эспрессо", "Крепкий эспрессо.\n💰 120 ₽"),
            ("Американо", "Эспрессо с горячей водой.\n💰 150 ₽"),
            ("Капучино", "Эспрессо с молочной пенкой.\n💰 200 ₽"),
            ("Латте", "Мягкий кофе с молоком.\n💰 220 ₽"),
        ],
    },
    "bakery": {
        "title": "🥐 Выпечка",
        "items": [
            ("Круассан", "Свежий слоёный круассан.\n💰 150 ₽"),
            ("Синнабон", "Булочка с корицей.\n💰 220 ₽"),
        ],
    },
    "desserts": {
        "title": "🍰 Десерты",
        "items": [
            ("Чизкейк", "Нежный чизкейк.\n💰 280 ₽"),
            ("Тирамису", "Итальянский десерт.\n💰 300 ₽"),
        ],
    },
}

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
)

router = Router()


# ==================== СОСТОЯНИЯ ====================
class Form(StatesGroup):
    staff_rating = State()
    staff_comment = State()
    shop_rating = State()
    shop_comment = State()


# ==================== ВСПОМОГАТЕЛЬНОЕ ====================
async def safe_edit(call: CallbackQuery, text: str, reply_markup=None) -> None:
    """Редактирует сообщение, не падая при 'message is not modified'."""
    try:
        await call.message.edit_text(text, reply_markup=reply_markup)
    except TelegramBadRequest as e:
        if "message is not modified" not in str(e):
            await call.message.answer(text, reply_markup=reply_markup)


# ==================== КЛАВИАТУРЫ ====================
def main_menu() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="⭐ Оценить сотрудника", callback_data="staff_start")],
            [InlineKeyboardButton(text="📝 Оставить отзыв о кофейне", callback_data="shop_start")],
            [InlineKeyboardButton(text="📖 Меню", callback_data="menu")],
            [InlineKeyboardButton(text="🌐 Наш сайт", url=SHOP_SITE)],
            [InlineKeyboardButton(text="ℹ️ О кофейне", callback_data="about")],
        ]
    )


def staff_menu() -> InlineKeyboardMarkup:
    rows = [
        [InlineKeyboardButton(text=f"👤 {name}", callback_data=f"staff:{name}")]
        for name in STAFF
    ]
    rows.append([InlineKeyboardButton(text="⬅️ Назад", callback_data="main")])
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
            [InlineKeyboardButton(text="⬅️ Назад", callback_data="main")],
        ]
    )


def skip_menu(prefix: str) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="⏭ Пропустить комментарий", callback_data=f"{prefix}:skip")],
        ]
    )


def menu_categories() -> InlineKeyboardMarkup:
    rows = [
        [InlineKeyboardButton(text=data["title"], callback_data=f"cat:{key}")]
        for key, data in MENU.items()
    ]
    rows.append([InlineKeyboardButton(text="⬅️ Назад", callback_data="main")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def category_items(key: str) -> InlineKeyboardMarkup:
    rows = [
        [InlineKeyboardButton(text=name, callback_data=f"item:{key}:{i}")]
        for i, (name, _) in enumerate(MENU[key]["items"])
    ]
    rows.append([InlineKeyboardButton(text="⬅️ Назад", callback_data="menu")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def item_view(key: str) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="⬅️ Назад", callback_data=f"cat:{key}")],
            [InlineKeyboardButton(text="🏠 В начало", callback_data="main")],
        ]
    )


def menu_text() -> str:
    return (
        f"☕️ <b>{SHOP_NAME}</b>\n\n"
        "Мы рады видеть вас! Выберите действие ниже 👇"
    )


def stars(score) -> str:
    """Превращает оценку в наглядные звёзды: '4/5 ⭐️⭐️⭐️⭐️'."""
    try:
        n = int(score)
    except (TypeError, ValueError):
        return "—"
    return f"{n}/5 {'⭐️' * n}"


# ==================== /start ====================
@router.message(CommandStart())
async def cmd_start(message: Message, state: FSMContext):
    await state.clear()
    await message.answer(menu_text(), reply_markup=main_menu())


# ==================== ОБЩИЕ ХЕНДЛЕРЫ ====================
@router.callback_query(F.data == "main")
async def back_to_main(call: CallbackQuery, state: FSMContext):
    await state.clear()
    await safe_edit(call, menu_text(), main_menu())
    await call.answer()


@router.callback_query(F.data == "about")
async def about(call: CallbackQuery):
    await safe_edit(
        call,
        f"☕️ <b>{SHOP_NAME}</b>\n\n"
        f"📍 {SHOP_ADDRESS}\n"
        f"🕐 {SHOP_HOURS}\n"
        f"🌐 {SHOP_SITE}\n\n"
        "Спасибо, что выбираете нас! 💛",
        main_menu(),
    )
    await call.answer()


# ==================== МЕНЮ КОФЕЙНИ ====================
@router.callback_query(F.data == "menu")
async def show_menu(call: CallbackQuery, state: FSMContext):
    await state.clear()
    await safe_edit(
        call,
        "📖 <b>Наше меню</b>\n\nВыберите категорию 👇",
        menu_categories(),
    )
    await call.answer()


@router.callback_query(F.data.startswith("cat:"))
async def show_category(call: CallbackQuery):
    key = call.data.split(":", 1)[1]
    if key not in MENU:
        await call.answer("Категория не найдена", show_alert=True)
        return
    await safe_edit(
        call,
        f"<b>{MENU[key]['title']}</b>\n\nВыберите позицию 👇",
        category_items(key),
    )
    await call.answer()


@router.callback_query(F.data.startswith("item:"))
async def show_item(call: CallbackQuery):
    _, key, index = call.data.split(":", 2)
    index = int(index)
    if key not in MENU or index >= len(MENU[key]["items"]):
        await call.answer("Позиция не найдена", show_alert=True)
        return
    name, description = MENU[key]["items"][index]
    await safe_edit(
        call,
        f"<b>{name}</b>\n\n{description}",
        item_view(key),
    )
    await call.answer()


# ==================== ОЦЕНКА СОТРУДНИКА ====================
@router.callback_query(F.data == "staff_start")
async def staff_start(call: CallbackQuery, state: FSMContext):
    await state.set_state(Form.staff_rating)
    await safe_edit(
        call,
        "Выберите сотрудника, которого хотите оценить 👇",
        staff_menu(),
    )
    await call.answer()


@router.callback_query(Form.staff_rating, F.data.startswith("staff:"))
async def staff_chosen(call: CallbackQuery, state: FSMContext):
    name = call.data.split(":", 1)[1]
    await state.update_data(staff=name)
    await safe_edit(
        call,
        f"Вы выбрали: <b>{name}</b>\n\nПоставьте оценку 👇",
        rating_menu("srate"),
    )
    await call.answer()


@router.callback_query(Form.staff_rating, F.data.startswith("srate:"))
async def staff_rate(call: CallbackQuery, state: FSMContext):
    score = call.data.split(":", 1)[1]
    await state.update_data(rating=score)
    await state.set_state(Form.staff_comment)
    await safe_edit(
        call,
        "Спасибо! Хотите добавить комментарий? Напишите его сообщением или пропустите 👇",
        skip_menu("scom"),
    )
    await call.answer()


@router.callback_query(Form.staff_comment, F.data == "scom:skip")
async def staff_skip(call: CallbackQuery, state: FSMContext):
    data = await state.get_data()
    await send_staff_review(call.bot, data, call.from_user, comment="—")
    await state.clear()
    await safe_edit(call, "Спасибо за отзыв! 💛", main_menu())
    await call.answer()


@router.message(Form.staff_comment)
async def staff_comment(message: Message, state: FSMContext):
    if not message.text:
        await message.answer("Пожалуйста, отправьте текст или нажмите «Пропустить» 👇")
        return
    data = await state.get_data()
    await send_staff_review(message.bot, data, message.from_user, comment=message.text)
    await state.clear()
    await message.answer("Спасибо за отзыв! 💛", reply_markup=main_menu())


# ==================== ОТЗЫВ О КОФЕЙНЕ ====================
@router.callback_query(F.data == "shop_start")
async def shop_start(call: CallbackQuery, state: FSMContext):
    await state.set_state(Form.shop_rating)
    await safe_edit(call, "Оцените кофейню 👇", rating_menu("crate"))
    await call.answer()


@router.callback_query(Form.shop_rating, F.data.startswith("crate:"))
async def shop_rate(call: CallbackQuery, state: FSMContext):
    score = call.data.split(":", 1)[1]
    await state.update_data(rating=score)
    await state.set_state(Form.shop_comment)
    await safe_edit(
        call,
        "Спасибо! Хотите добавить комментарий? Напишите его сообщением или пропустите 👇",
        skip_menu("ccom"),
    )
    await call.answer()


@router.callback_query(Form.shop_comment, F.data == "ccom:skip")
async def shop_skip(call: CallbackQuery, state: FSMContext):
    data = await state.get_data()
    await send_shop_review(call.bot, data, call.from_user, comment="—")
    await state.clear()
    await safe_edit(call, "Спасибо за отзыв! 💛", main_menu())
    await call.answer()


@router.message(Form.shop_comment)
async def shop_comment(message: Message, state: FSMContext):
    if not message.text:
        await message.answer("Пожалуйста, отправьте текст или нажмите «Пропустить» 👇")
        return
    data = await state.get_data()
    await send_shop_review(message.bot, data, message.from_user, comment=message.text)
    await state.clear()
    await message.answer("Спасибо за отзыв! 💛", reply_markup=main_menu())


# ==================== ЗАЩИТА ОТ «ЗАСТРЕВАНИЯ» ====================
# Если юзер в состоянии оценки напишет текст вместо нажатия кнопки —
# подскажем, что нужно выбрать вариант кнопкой.
@router.message(Form.staff_rating)
@router.message(Form.shop_rating)
async def wrong_rating_input(message: Message):
    await message.answer("Пожалуйста, выберите вариант кнопкой 👇")


# ==================== ГЛАВНОЕ МЕНЮ (ПОСЛЕДНИМ!) ====================
# ⚠️ ВАЖНО: этот хендлер должен быть ПОСЛЕДНИМ в файле.
# Он ловит любое сообщение, когда отзыв НЕ заполняется.
@router.message(StateFilter(None))
async def any_message(message: Message):
    await message.answer(menu_text(), reply_markup=main_menu())


# ==================== ОТПРАВКА АДМИНАМ ====================
async def send_staff_review(bot: Bot, data: dict, user, comment: str):
    username = f"@{user.username}" if user.username else "—"
    text = (
        "⭐️ <b>Новый отзыв о сотруднике</b>\n\n"
        f"👤 Сотрудник: <b>{data.get('staff', '—')}</b>\n"
        f"🌟 Оценка: {stars(data.get('rating'))}\n"
        f"💬 Комментарий: {comment}\n\n"
        f"👤 От: {user.full_name} ({username})"
    )
    await _broadcast(bot, text)


async def send_shop_review(bot: Bot, data: dict, user, comment: str):
    username = f"@{user.username}" if user.username else "—"
    text = (
        "📝 <b>Новый отзыв о кофейне</b>\n\n"
        f"🌟 Оценка: {stars(data.get('rating'))}\n"
        f"💬 Комментарий: {comment}\n\n"
        f"👤 От: {user.full_name} ({username})"
    )
    await _broadcast(bot, text)


async def _broadcast(bot: Bot, text: str):
    if not ADMIN_IDS:
        logging.warning("ADMIN_IDS пуст — отзыв никому не отправлен: %s", text)
        return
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

    try:
        await dp.start_polling(bot)
    finally:
        # Корректно закрываем сессию при остановке
        await bot.session.close()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except (KeyboardInterrupt, SystemExit):
        logging.info("Бот остановлен")
