"""Настройки бота из переменных окружения и файла bot/.env."""

from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

BOT_ENV = Path(__file__).resolve().parents[1] / ".env"


class Settings(BaseSettings):
    """Конфигурация бота.

    Значения берутся из переменных окружения, а при их отсутствии — из `bot/.env`.
    Все поля обязательны: бот не стартует, если чего-то не хватает.

    Attributes:
        bot_token: Токен Telegram-бота (от BotFather).
        api_url: Базовый адрес API бэкенда, например `http://127.0.0.1:8000/api/v1`.
        internal_api_token: Служебный токен, который бот шлёт бэкенду в X-Service-Token.
        support_contact: Контакт поддержки для раздела «Поддержка» (например, `@your_support`).
    """

    bot_token: str
    api_url: str
    internal_api_token: str
    support_contact: str
    model_config = SettingsConfigDict(env_file=BOT_ENV)


settings = Settings()
