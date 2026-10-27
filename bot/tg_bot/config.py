"""Настройки бота из переменных окружения и файла bot/.env."""

from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

BOT_ENV = Path(__file__).resolve().parents[1] / ".env"


class Settings(BaseSettings):
    """Конфигурация бота.

    Значения берутся из переменных окружения, а при их отсутствии — из `bot/.env`.
    Поля без значения по умолчанию обязательны: бот не стартует, если их не хватает.

    Attributes:
        bot_token: Токен Telegram-бота (от BotFather).
        api_url: Базовый адрес API бэкенда, например `http://127.0.0.1:8000/api/v1`.
        internal_api_token: Служебный токен, который бот шлёт бэкенду в X-Service-Token.
        support_contact: Контакт поддержки для раздела «Поддержка» (например, `@your_support`).
        telegram_api_url: Адрес Telegram Bot API. Необязательно: по умолчанию официальный;
            меняется, если api.telegram.org недоступен с сервера и запросы идут через свой прокси.
    """

    bot_token: str
    api_url: str
    internal_api_token: str
    support_contact: str
    telegram_api_url: str = "https://api.telegram.org"
    model_config = SettingsConfigDict(env_file=BOT_ENV)


settings = Settings()
