import asyncio
import csv
import io
import logging
import os
import sqlite3
import subprocess
import sys

# Автоустановка библиотек, если хостинг их не поставил
try:
    import qrcode
except ImportError:
    subprocess.check_call([sys.executable, "-m", "pip", "install", "qrcode[pil]"])
    import qrcode

try:
    import aiogram  # noqa: F401
except ImportError:
    subprocess.check_call([sys.executable, "-m", "pip", "install", "aiogram>=3.4"])

from aiogram import Bot, Dispatcher, F
from aiogram.filters import Command, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.types import (
    BufferedInputFile,
    CallbackQuery,
    KeyboardButton,
    Message,
    ReplyKeyboardMarkup,
)
from aiogram.utils.keyboard import InlineKeyboardBuilder

# ===================== НАСТРОЙКИ =====================
# Впишите свои значения в кавычки ниже.
TOKEN = os.getenv("BOT_TOKEN", "PUT_TOKEN_HERE")   # токен из @BotFather
OWNER_ID = int(os.getenv("OWNER_ID", "0"))         # ваш Telegram ID (только цифры)
YANDEX_URL = os.getenv(
    "YANDEX_URL",
    "https://yandex.ru/maps/org/kofe_seychas/92180884721/reviews/",
)
SHOP_NAME = os.getenv("SHOP_NAME", "Кофе сейчас")
STAFF = [s.strip() for s in os.getenv("STAFF", "Артем,Надя").split(",") if s.strip()]
DB_PATH = os.getenv("DB_PATH", "reviews.db")
TZ_OFFSET = int(os.getenv("TZ_OFFSET", "3"))  # часовой пояс (Москва = 3)

TAGS = [
    "Долго ждал",
    "Невкусно",
    "Грубое обслуживание",
    "Грязно",
    "Высокая цена",
    "Ошибка в заказе",
    "Другое",
]
GOOD_FROM = 4  # с какой оценки предлагаем Яндекс
BTN_REVIEW = "☕ Оставить отзыв"
# =====================================================

logging.basicConfig(level=logging.INFO)

db = sqlite3.connect(DB_PATH)
db.execute(
    """CREATE TABLE IF NOT EXISTS reviews(
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    created TEXT DEFAULT CURRENT_TIMESTAMP,
    user_id INTEGER,
    username TEXT,
    staff TEXT,
    product INTEGER,
    service INTEGER,
    tags TEXT,
    comment TEXT,
    reply TEXT)"""
)
# Если база создана старой версией бота, добавим колонку reply
try:
    db.execute("ALTER TABLE reviews ADD COLUMN reply TEXT")
except sqlite3.OperationalError:
    pass
db.commit()


class Form(StatesGroup):
    staff = State()
    product = State()
    service = State()
    tags = State()
    comment = State()


class OwnerForm(StatesGroup):
    reply = State()


dp = Dispatcher(storage=MemoryStorage())

main_kb = ReplyKeyboardMarkup(
    keyboard=[[KeyboardButton(text=BTN_REVIEW)]],
    resize_keyboard=True,
)


def stars_kb(prefix: str):
    kb = InlineKeyboardBuilder()
    for i in range(5, 0, -1):
        kb.button(text="⭐" * i, callback_data=f"{prefix}_{i}")
    kb.adjust(1)
    return kb.as_markup()


def tags_kb(selected: list[int]):
    kb = InlineKeyboardBuilder()
    for i, t in enumerate(TAGS):
        mark = "✅ " if i in selected else ""
        kb.button(text=mark + t, callback_data=f"tag_{i}")
    kb.button(text="➡️ Готово", callback_data="tag_done")
    kb.adjust(2)
    return kb.as_markup()


def skip_kb():
    kb = InlineKeyboardBuilder()
    kb.button(text="Пропустить", callback_data="skip")
    return kb.as_markup()


# ---------- Начало ----------
@dp.message(CommandStart())
@dp.message(F.text == BTN_REVIEW)
async def start(m: Message, state: FSMContext):
    await state.clear()
    await m.answer(f"Привет! Это «{SHOP_NAME}» ☕\nОтзыв займёт меньше минуты.", reply_markup=main_kb)
    kb = InlineKeyboardBuilder()
    for i, name in enumerate(STAFF):
        kb.button(text=name, callback_data=f"staff_{i}")
    kb.button(text="Не помню / не важно", callback_data="staff_none")
    kb.adjust(2)
    await state.set_state(Form.staff)
    await m.answer("Кто вас обслуживал?", reply_markup=kb.as_markup())


@dp.callback_query(Form.staff, F.data.startswith("staff_"))
async def pick_staff(c: CallbackQuery, state: FSMContext):
    val = c.data.split("_")[1]
    name = "Не указан" if val == "none" else STAFF[int(val)]
    await state.update_data(staff=name, tags=[])
    await state.set_state(Form.product)
    await c.message.edit_text("Как вам напиток / еда?", reply_markup=stars_kb("prod"))
    await c.answer()


@dp.callback_query(Form.product, F.data.startswith("prod_"))
async def pick_product(c: CallbackQuery, state: FSMContext):
    await state.update_data(product=int(c.data.split("_")[1]))
    await state.set_state(Form.service)
    await c.message.edit_text("Как вам обслуживание?", reply_markup=stars_kb("serv"))
    await c.answer()


@dp.callback_query(Form.service, F.data.startswith("serv_"))
async def pick_service(c: CallbackQuery, state: FSMContext):
    await state.update_data(service=int(c.data.split("_")[1]))
    data = await state.get_data()
    if min(data["product"], data["service"]) < GOOD_FROM:
        await state.set_state(Form.tags)
        await c.message.edit_text(
            "Жаль, что не всё понравилось 😔\nЧто именно пошло не так? Можно выбрать несколько:",
            reply_markup=tags_kb([]),
        )
    else:
        await state.set_state(Form.comment)
        await c.message.edit_text(
            "Рады, что вам понравилось! 😊\nХотите что-то добавить? Напишите сообщением или нажмите «Пропустить».",
            reply_markup=skip_kb(),
        )
    await c.answer()


@dp.callback_query(Form.tags, F.data.startswith("tag_"))
async def pick_tags(c: CallbackQuery, state: FSMContext):
    val = c.data.split("_")[1]
    data = await state.get_data()
    selected = data.get("tags", [])
    if val == "done":
        await state.set_state(Form.comment)
        await c.message.edit_text(
            "Расскажите подробнее, что случилось (по желанию). Напишите сообщением или нажмите «Пропустить».",
            reply_markup=skip_kb(),
        )
    else:
        i = int(val)
        selected = [x for x in selected if x != i] if i in selected else selected + [i]
        await state.update_data(tags=selected)
        await c.message.edit_reply_markup(reply_markup=tags_kb(selected))
    await c.answer()


@dp.callback_query(Form.comment, F.data == "skip")
async def skip_comment(c: CallbackQuery, state: FSMContext, bot: Bot):
    await c.message.edit_reply_markup(reply_markup=None)
    await finish(c.from_user, c.message, state, bot, "")
    await c.answer()


@dp.message(Form.comment, F.text)
async def get_comment(m: Message, state: FSMContext, bot: Bot):
    await finish(m.from_user, m, state, bot, m.text.strip())


async def finish(user, msg: Message, state: FSMContext, bot: Bot, comment: str):
    d = await state.get_data()
    tags = ", ".join(TAGS[i] for i in d.get("tags", []))
    cur = db.execute(
        "INSERT INTO reviews(user_id, username, staff, product, service, tags, comment) VALUES(?,?,?,?,?,?,?)",
        (user.id, user.username, d["staff"], d["product"], d["service"], tags, comment),
    )
    db.commit()
    review_id = cur.lastrowid
    await state.clear()

    good = min(d["product"], d["service"]) >= GOOD_FROM
    if good:
        kb = InlineKeyboardBuilder()
        kb.button(text="⭐ Оставить отзыв на Яндексе", url=YANDEX_URL)
        await msg.answer(
            "Спасибо! 🧡 Нам будет очень приятно, если вы поделитесь отзывом на Яндекс Картах:",
            reply_markup=kb.as_markup(),
        )
    else:
        await msg.answer(
            "Спасибо за честный отзыв 🙏 Мы передали его руководству и обязательно разберёмся."
        )

    # Уведомляем руководителя: все негативные и все отзывы с текстом
    if OWNER_ID and (not good or comment):
        who = f"@{user.username}" if user.username else f"id {user.id}"
        title = "🚨 Негативный отзыв" if not good else "💬 Новый отзыв"
        kb = InlineKeyboardBuilder()
        kb.button(text="✉️ Ответить гостю", callback_data=f"reply_{review_id}")
        await bot.send_message(
            OWNER_ID,
            f"{title} #{review_id}\n"
            f"Сотрудник: {d['staff']}\n"
            f"Продукт: {'⭐' * d['product']}\n"
            f"Обслуживание: {'⭐' * d['service']}\n"
            f"Причины: {tags or '—'}\n"
            f"Комментарий: {comment or '—'}\n"
            f"Гость: {who}",
            reply_markup=kb.as_markup(),
        )


# ---------- Руководитель ----------
owner = F.from_user.id == OWNER_ID


# Ответ гостю
@dp.callback_query(F.data.startswith("reply_"), owner)
async def reply_start(c: CallbackQuery, state: FSMContext):
    review_id = int(c.data.split("_")[1])
    await state.set_state(OwnerForm.reply)
    await state.update_data(review_id=review_id)
    await c.message.answer(f"Напишите ответ гостю на отзыв #{review_id}.\nОтмена: /cancel")
    await c.answer()


@dp.message(Command("cancel"), owner)
async def cancel(m: Message, state: FSMContext):
    await state.clear()
    await m.answer("Отменено.")


@dp.message(OwnerForm.reply, F.text, owner)
async def reply_send(m: Message, state: FSMContext, bot: Bot):
    d = await state.get_data()
    row = db.execute("SELECT user_id FROM reviews WHERE id=?", (d["review_id"],)).fetchone()
    await state.clear()
    if not row:
        return await m.answer("Отзыв не найден.")
    try:
        await bot.send_message(
            row[0], f"💬 Ответ от руководства «{SHOP_NAME}»:\n\n{m.text}"
        )
    except Exception:
        return await m.answer("Не удалось отправить: гость мог заблокировать бота.")
    db.execute("UPDATE reviews SET reply=? WHERE id=?", (m.text, d["review_id"]))
    db.commit()
    await m.answer("✅ Ответ отправлен гостю.")


@dp.message(Command("stats"), owner)
async def stats(m: Message):
    n, p, s = db.execute("SELECT COUNT(*), AVG(product), AVG(service) FROM reviews").fetchone()
    low = db.execute("SELECT COUNT(*) FROM reviews WHERE product<4 OR service<4").fetchone()[0]
    await m.answer(
        f"📊 Отзывов: {n}\n"
        f"Продукт: {p or 0:.2f}\n"
        f"Обслуживание: {s or 0:.2f}\n"
        f"Негативных: {low}"
    )


# Рейтинг по дням (виден только владельцу)
@dp.message(Command("days"), owner)
async def days(m: Message):
    shift = f"{TZ_OFFSET:+d} hours"
    rows = db.execute(
        """SELECT date(created, ?) AS d, COUNT(*), AVG(product), AVG(service),
           SUM(CASE WHEN product<4 OR service<4 THEN 1 ELSE 0 END)
           FROM reviews GROUP BY d ORDER BY d DESC LIMIT 14""",
        (shift,),
    ).fetchall()
    if not rows:
        return await m.answer("Пока нет данных.")
    text = "Дата        Отз  Прод  Серв  Плох\n"
    for d, cnt, p, s, bad in rows:
        text += f"{d[5:]:<10}  {cnt:<3}  {p:.1f}   {s:.1f}   {bad}\n"
    await m.answer(f"📅 Рейтинг по дням (14 дней)\n\n```\n{text}```", parse_mode="Markdown")


@dp.message(Command("staff"), owner)
async def staff_stats(m: Message):
    rows = db.execute(
        """SELECT staff, COUNT(*), AVG(service),
           SUM(CASE WHEN service<4 THEN 1 ELSE 0 END)
           FROM reviews GROUP BY staff ORDER BY AVG(service) DESC"""
    ).fetchall()
    if not rows:
        return await m.answer("Пока нет данных.")
    text = "👥 По сотрудникам (оценка сервиса):\n\n"
    for name, cnt, avg, bad in rows:
        text += f"{name}: {avg:.2f} ⭐ | отзывов: {cnt} | плохих: {bad}\n"
    await m.answer(text)


@dp.message(Command("bad"), owner)
async def bad(m: Message):
    rows = db.execute(
        """SELECT id, created, staff, product, service, tags, comment FROM reviews
           WHERE product<4 OR service<4 ORDER BY id DESC LIMIT 10"""
    ).fetchall()
    if not rows:
        return await m.answer("Негативных отзывов нет 🎉")
    text = "Последние негативные отзывы:\n\n"
    for i, c, st, p, s, t, cm in rows:
        text += f"#{i} {c[:16]} | {st}\nПродукт {p}, сервис {s}\n{t or '—'}\n{cm or ''}\n\n"
    await m.answer(text[:4000])


@dp.message(Command("export"), owner)
async def export(m: Message):
    rows = db.execute(
        "SELECT created, staff, product, service, tags, comment, username, reply FROM reviews ORDER BY id"
    ).fetchall()
    buf = io.StringIO()
    w = csv.writer(buf, delimiter=";")
    w.writerow(["Дата", "Сотрудник", "Продукт", "Сервис", "Причины", "Комментарий", "Username", "Ответ"])
    w.writerows(rows)
    data = buf.getvalue().encode("utf-8-sig")
    await m.answer_document(BufferedInputFile(data, filename="reviews.csv"))


# QR-код на бота
@dp.message(Command("qr"), owner)
async def qr(m: Message, bot: Bot):
    me = await bot.get_me()
    link = f"https://t.me/{me.username}"
    img = qrcode.QRCode(box_size=20, border=2)
    img.add_data(link)
    img.make(fit=True)
    pic = img.make_image(fill_color="black", back_color="white")
    buf = io.BytesIO()
    pic.save(buf, format="PNG")
    await m.answer_document(
        BufferedInputFile(buf.getvalue(), filename="qr_bot.png"),
        caption=f"QR-код для печати\n{link}",
    )


@dp.message(Command("help"), owner)
async def help_owner(m: Message):
    await m.answer(
        "/stats: общая статистика\n"
        "/days: рейтинг по дням\n"
        "/staff: по сотрудникам\n"
        "/bad: последние негативные\n"
        "/export: выгрузка в CSV\n"
        "/qr: QR-код на бота"
    )


async def main():
    bot = Bot(TOKEN)
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())

