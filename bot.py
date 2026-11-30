# -*- coding: utf-8 -*-
"""
Бот отзывов для кофейни.
Работает на стандартной библиотеке Python (без внешних зависимостей).
Ищет токен и ID владельца под всеми популярными именами переменных окружения.
"""

import os
import json
import time
import random
import logging
import urllib.request
import urllib.parse

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(message)s",
)
log = logging.getLogger("reviews")

# ----------------------------------------------------------------------------
# НАСТРОЙКИ
# ----------------------------------------------------------------------------

SHOP_NAME = "Кофе Здесть&Сейчас"

# Ссылка на отзывы о кофейне на Яндекс Картах.
REVIEW_URL = "https://yandex.ru/maps/?text=%D0%9A%D0%BE%D1%84%D0%B5%20%D0%97%D0%B4%D0%B5%D1%81%D1%82%D1%8C%26%D0%A1%D0%B5%D0%B9%D1%87%D0%B0%D1%81%20%D0%A1%D0%BE%D0%B2%D0%B5%D1%82%D1%81%D0%BA%D0%B8%D0%B9%20%D0%BF%D1%80%D0%BE%D1%81%D0%BF%D0%B5%D0%BA%D1%82%2047%D0%90%20%D0%9A%D0%B0%D0%BB%D0%B8%D0%BD%D0%B8%D0%BD%D0%B3%D1%80%D0%B0%D0%B4"

PROMO_CODES = [
    "СПАСИБО10", "УЮТ15", "КОФЕ5", "ГОСТЬ10", "ТЕПЛО15",
]

CATEGORIES = {
    "coffee": ("☕ Кофе и еда", "напиток, десерт, свежесть, вкус"),
    "place": ("🏠 Место и атмосфера", "уют, музыка, чистота, Wi-Fi"),
    "staff": ("👤 Сотрудник", "скорость, вежливость, помощь"),
}


def pick_env(names, default=None):
    """Возвращает первое непустое значение из списка имён переменных."""
    for name in names:
        value = os.environ.get(name)
        if value and value.strip():
            return value.strip()
    return default


TOKEN = pick_env([
    "TOKEN", "BOT_TOKEN", "TELEGRAM_BOT_TOKEN", "TG_BOT_TOKEN",
    "TELEGRAM_TOKEN", "API_TOKEN", "BOT_API_TOKEN", "TOKEN_BOT",
])

OWNER_ID = pick_env([
    "OWNER_ID", "OWNER", "OWNERID", "ADMIN_ID", "ADMIN",
    "TELEGRAM_CHAT_ID", "CHAT_ID", "OWNER_TELEGRAM_ID",
])

API = "https://api.telegram.org/bot{token}/{method}"

# состояние диалогов: chat_id -> {"cat": ..., "rating": ...}
sessions = {}


# ----------------------------------------------------------------------------
# TELEGRAM API
# ----------------------------------------------------------------------------

def api(method, **params):
    url = API.format(token=TOKEN, method=method)
    data = json.dumps(params).encode("utf-8") if params else None
    req = urllib.request.Request(
        url,
        data=data,
        headers={"Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8", "ignore")
        log.error("HTTP %s на %s: %s", e.code, method, body)
        return {"ok": False, "description": body}
    except Exception as e:
        log.error("Сеть на %s: %s", method, e)
        return {"ok": False, "description": str(e)}


def send(chat_id, text, keyboard=None, preview=False):
    params = {
        "chat_id": chat_id,
        "text": text,
        "parse_mode": "HTML",
        "disable_web_page_preview": not preview,
    }
    if keyboard:
        params["reply_markup"] = {"inline_keyboard": keyboard}
    return api("sendMessage", **params)


def edit(chat_id, message_id, text, keyboard=None):
    params = {
        "chat_id": chat_id,
        "message_id": message_id,
        "text": text,
        "parse_mode": "HTML",
        "disable_web_page_preview": True,
    }
    if keyboard:
        params["reply_markup"] = {"inline_keyboard": keyboard}
    return api("editMessageText", **params)


def answer_callback(callback_id, text=""):
    api("answerCallbackQuery", callback_query_id=callback_id, text=text)


# ----------------------------------------------------------------------------
# КЛАВИАТУРЫ
# ----------------------------------------------------------------------------

def categories_keyboard():
    rows = []
    for key, (title, _hint) in CATEGORIES.items():
        rows.append([{"text": title, "callback_data": "cat:" + key}])
    return rows


def stars_keyboard(cat):
    row = [
        {"text": str(n) + " ⭐", "callback_data": "rate:" + cat + ":" + str(n)}
        for n in range(1, 6)
    ]
    return [row]


# ----------------------------------------------------------------------------
# ТЕКСТЫ
# ----------------------------------------------------------------------------

def welcome_text():
    return (
        "Здравствуйте! Это <b>" + SHOP_NAME + "</b> 👋\n\n"
        "Нам важно знать, как всё прошло. Выберите, о чём хотите рассказать — "
        "это займёт меньше минуты."
    )


def thanks_text(rating):
    if rating == 5:
        head = "Огромное спасибо! 💛"
    else:
        head = "Спасибо за высокую оценку! 💛"
    return (
        head + "\n\n"
        "Нам будет очень приятно, если вы расскажете об этом на картах — "
        "это лучшая поддержка для маленькой кофейни.\n\n"
        "А за отзыв — подарок: назовите на кассе код\n"
        "<b>" + random.choice(PROMO_CODES) + "</b>\n\n"
        "Хорошего дня!"
    )


def sorry_text():
    return (
        "Спасибо, что честно. Нам жаль, что так вышло.\n\n"
        "Напишите, пожалуйста, одним сообщением, что именно пошло не так — "
        "мы прочитаем лично и постараемся исправить."
    )


# ----------------------------------------------------------------------------
# ЛОГИКА
# ----------------------------------------------------------------------------

def notify_owner(text):
    if not OWNER_ID:
        log.warning("OWNER_ID не задан — уведомление не отправлено")
        return
    send(OWNER_ID, text)


def handle_message(msg):
    chat_id = msg["chat"]["id"]
    text = (msg.get("text") or "").strip()
    user = msg.get("from", {})
    name = user.get("first_name") or "Гость"

    if text.startswith("/start"):
        sessions.pop(chat_id, None)
        send(chat_id, welcome_text(), categories_keyboard())
        return

    session = sessions.get(chat_id)
    if session and session.get("rating") and not session.get("done"):
        # это текст-жалоба
        cat = session["cat"]
        rating = session["rating"]
        title = CATEGORIES[cat][0]
        sessions[chat_id]["done"] = True

        send(
            chat_id,
            "Записали. Спасибо, что нашли время — это правда помогает.\n\n"
            "Если хотите, оставьте отзыв и на картах: иногда это быстрее "
            "доводит проблему до руководства.\n" + REVIEW_URL,
        )

        notify_owner(
            "⚠️ <b>Недовольный гость</b>\n"
            "Категория: " + title + "\n"
            "Оценка: " + str(rating) + "/5\n"
            "Гость: " + name + " (id " + str(chat_id) + ")\n\n"
            "Текст: " + (text or "—")
        )
        return

    send(chat_id, welcome_text(), categories_keyboard())


def handle_callback(cb):
    data = cb.get("data", "")
    cb_id = cb["id"]
    msg = cb.get("message", {})
    chat_id = msg.get("chat", {}).get("id")
    message_id = msg.get("message_id")
    user = cb.get("from", {})
    name = user.get("first_name") or "Гость"

    if data.startswith("cat:"):
        cat = data.split(":", 1)[1]
        if cat not in CATEGORIES:
            answer_callback(cb_id)
            return
        title, hint = CATEGORIES[cat]
        sessions[chat_id] = {"cat": cat, "rating": None, "done": False}
        answer_callback(cb_id)
        edit(
            chat_id, message_id,
            title + "\n\nОцените по шкале от 1 до 5.\n"
            "<i>Что смотрим: " + hint + "</i>",
            stars_keyboard(cat),
        )
        return

    if data.startswith("rate:"):
        _, cat, rating_str = data.split(":")
        rating = int(rating_str)
        if cat not in CATEGORIES:
            answer_callback(cb_id)
            return
        title = CATEGORIES[cat][0]
        session = sessions.setdefault(chat_id, {})
        session.update({"cat": cat, "rating": rating, "done": False})
        answer_callback(cb_id)

        if rating >= 4:
            session["done"] = True
            sessions.pop(chat_id, None)
            edit(chat_id, message_id, thanks_text(rating))
            send(
                chat_id,
                "Оставить отзыв на Яндекс Картах",
                [[{"text": "⭐ Оставить отзыв", "url": REVIEW_URL}]],
            )
            notify_owner(
                "✅ <b>Хороший отзыв</b>\n"
                "Категория: " + title + "\n"
                "Оценка: " + str(rating) + "/5\n"
                "Гость: " + name + " (id " + str(chat_id) + ")"
            )
        else:
            edit(chat_id, message_id, sorry_text())
            notify_owner(
                "⚠️ <b>Низкая оценка</b>\n"
                "Категория: " + title + "\n"
                "Оценка: " + str(rating) + "/5\n"
                "Гость: " + name + " (id " + str(chat_id) + ")\n"
                "Ждём комментарий..."
            )
        return

    answer_callback(cb_id)


# ----------------------------------------------------------------------------
# ЗАПУСК
# ----------------------------------------------------------------------------

def main():
    log.info("=== Старт бота ===")
    if TOKEN:
        log.info("TOKEN: найден, длина %s", len(TOKEN))
    else:
        log.error("TOKEN: НЕ НАЙДЕН. Добавьте переменную TOKEN в настройках бота.")
        log.error("Доступные переменные: %s", sorted(os.environ.keys()))
        return
    if OWNER_ID:
        log.info("OWNER_ID: %s", OWNER_ID)
    else:
        log.warning("OWNER_ID: не задан, уведомления владельцу не придут")

    me = api("getMe")
    if not me.get("ok"):
        log.error("getMe не прошёл: %s", me.get("description"))
        return
    log.info("Бот: @%s (%s)", me["result"].get("username"), me["result"].get("id"))

    api("deleteWebhook")
    log.info("Ожидание сообщений...")

    offset = 0
    while True:
        try:
            resp = api(
                "getUpdates",
                offset=offset,
                timeout=30,
                allowed_updates=["message", "callback_query"],
            )
            if not resp.get("ok"):
                time.sleep(3)
                continue
            for upd in resp.get("result", []):
                offset = upd["update_id"] + 1
                try:
                    if "message" in upd:
                        handle_message(upd["message"])
                    elif "callback_query" in upd:
                        handle_callback(upd["callback_query"])
                except Exception as e:
                    log.exception("Ошибка обработки: %s", e)
        except Exception as e:
            log.exception("Ошибка цикла: %s", e)
            time.sleep(3)


if __name__ == "__main__":
    main()
