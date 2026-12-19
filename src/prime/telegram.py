"""Отправка в Telegram через sendMessage/sendPhoto. Токен берётся только из .env."""

import io
import logging
import time

import requests

from prime import settings

LIMIT = 4096


def _post(method, data=None, files=None, attempts=3):
    if not settings.TELEGRAM_TOKEN or not settings.TELEGRAM_CHAT_ID:
        logging.error("Telegram не настроен: нет TELEGRAM_BOT_TOKEN или TELEGRAM_CHAT_ID")
        return False
    url = f"https://api.telegram.org/bot{settings.TELEGRAM_TOKEN}/{method}"
    payload = {"chat_id": settings.TELEGRAM_CHAT_ID, **(data or {})}
    for attempt in range(1, attempts + 1):
        try:
            response = requests.post(url, data=payload, files=files, timeout=20)
            if response.ok:
                return True
            logging.warning("Telegram %s: HTTP %s, попытка %d/%d",
                            method, response.status_code, attempt, attempts)
        except requests.RequestException as exc:
            # в тексте исключения может быть URL с токеном — пишем только тип
            logging.warning("Telegram %s: %s, попытка %d/%d", method, type(exc).__name__, attempt, attempts)
        if attempt < attempts:
            time.sleep(2)
    return False


def send_message(text):
    ok = True
    for i in range(0, len(text), LIMIT):
        ok = _post("sendMessage", {"text": text[i:i + LIMIT]}) and ok
    return ok


def send_photo(figure, caption=""):
    buffer = io.BytesIO()
    figure.savefig(buffer, format="png", dpi=130)
    buffer.seek(0)
    return _post("sendPhoto", {"caption": caption[:1000]}, files={"photo": ("waterfall.png", buffer)})