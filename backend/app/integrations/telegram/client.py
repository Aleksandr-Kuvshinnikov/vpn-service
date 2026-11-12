"""Асинхронный клиент Telegram Bot API (отправка сообщений) и фабрика для него."""

import json
import logging

import httpx

from app.core.config import Settings
from app.integrations.telegram.exceptions import TelegramError


def create_telegram_http(settings: Settings) -> httpx.AsyncClient:
    """Создаёт httpx-клиент, привязанный к боту из настроек.

    Telegram принимает токен прямо в адресе (`/bot<token>/метод`), поэтому он
    попадает в URL каждого запроса. Чтобы токен не утёк в логи, уровень логгера
    `httpx` поднимается до WARNING: на INFO он печатает полный URL каждого запроса.

    Args:
        settings: Настройки приложения (bot_token, telegram_api_url).

    Returns:
        Незакрытый `httpx.AsyncClient`; закрывать его должен владелец (lifespan).
    """
    logging.getLogger("httpx").setLevel(logging.WARNING)

    return httpx.AsyncClient(
        base_url=f"{settings.telegram_api_url.rstrip('/')}/bot{settings.bot_token}/",
        timeout=10.0,
    )


class TelegramClient:
    """Тонкая обёртка над Telegram Bot API.

    Умеет только отправлять сообщения. Все сбои (сеть, таймаут, отказ Telegram)
    приводятся к `TelegramError` с безопасным текстом без URL и токена.
    """

    def __init__(self, http: httpx.AsyncClient) -> None:
        """Сохраняет готовый HTTP-клиент.

        Args:
            http: Клиент из `create_telegram_http`; передаётся снаружи,
                чтобы его можно было подменить в тестах.
        """
        self.http = http

    async def send_message(self, chat_id: int, text: str, reply_markup: dict | None = None) -> None:
        """Отправляет пользователю сообщение в HTML-режиме.

        Для личных чатов `chat_id` совпадает с Telegram ID пользователя.

        Args:
            chat_id: Кому отправить (Telegram ID).
            text: Текст сообщения; допустимы HTML-теги Telegram (`<b>`, `<code>`).
            reply_markup: Inline-клавиатура в формате Bot API (`InlineKeyboardMarkup`) или None.

        Raises:
            TelegramError: Сеть недоступна, таймаут или Telegram вернул ошибку
                (например, пользователь не запускал бота или заблокировал его).
        """
        payload: dict = {"chat_id": chat_id, "text": text, "parse_mode": "HTML"}
        if reply_markup is not None:
            payload["reply_markup"] = reply_markup

        try:
            resp = await self.http.post("sendMessage", json=payload)
        except httpx.HTTPError as e:
            # `from None`: в цепочке исключений httpx может лежать URL с токеном
            raise TelegramError(f"Telegram request failed: {type(e).__name__}") from None

        self._check(resp)

    async def send_photo(
        self,
        chat_id: int,
        photo: bytes,
        caption: str,
        reply_markup: dict | None = None,
        filename: str = "banner.png",
    ) -> None:
        """Отправляет картинку с подписью в HTML-режиме (баннер экрана бота).

        Файл уходит multipart-запросом, поэтому клавиатура передаётся JSON-строкой.

        Args:
            chat_id: Кому отправить (Telegram ID).
            photo: Содержимое PNG/JPEG.
            caption: Подпись (до 1024 символов), HTML-теги Telegram допустимы.
            reply_markup: Inline-клавиатура в формате Bot API или None.
            filename: Имя файла в запросе (Telegram по нему определяет тип).

        Raises:
            TelegramError: Сеть недоступна, таймаут или Telegram вернул ошибку.
        """
        data: dict = {"chat_id": str(chat_id), "caption": caption, "parse_mode": "HTML"}
        if reply_markup is not None:
            data["reply_markup"] = json.dumps(reply_markup, ensure_ascii=False)

        try:
            resp = await self.http.post(
                "sendPhoto", data=data, files={"photo": (filename, photo, "image/png")}
            )
        except httpx.HTTPError as e:
            raise TelegramError(f"Telegram request failed: {type(e).__name__}") from None

        self._check(resp)

    @staticmethod
    def _check(resp: httpx.Response) -> None:
        """Бросает `TelegramError`, если Telegram ответил не `ok`."""
        try:
            data = resp.json()
        except ValueError:
            data = {}

        if resp.status_code != 200 or not data.get("ok"):
            description = data.get("description", "no description")
            raise TelegramError(f"Telegram API error {resp.status_code}: {description}")
