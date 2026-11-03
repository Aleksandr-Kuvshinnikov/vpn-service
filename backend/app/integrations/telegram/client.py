"""Асинхронный клиент Telegram Bot API (отправка сообщений) и фабрика для него."""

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

        try:
            data = resp.json()
        except ValueError:
            data = {}

        if resp.status_code != 200 or not data.get("ok"):
            description = data.get("description", "no description")
            raise TelegramError(f"Telegram API error {resp.status_code}: {description}")
