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
        docs_offer_url: Ссылка на пользовательское соглашение (оферту). Необязательно: если не
            задана, кнопка и строка с офертой не показываются.
        docs_privacy_url: Ссылка на политику конфиденциальности. Необязательно, как и оферта.
        telegram_api_url: Адрес Telegram Bot API. Необязательно: по умолчанию официальный;
            меняется, если api.telegram.org недоступен с сервера и запросы идут через свой прокси.
        healthcheck_url: Адрес для пинга «я жив» раз в минуту (heartbeat-монитор, например
            UptimeRobot). Пусто — бот ничего не пингует.
        bonus_channel: Канал для бонуса «+N дней за подписку» в виде `@имя_канала`. Бот должен
            быть администратором канала (иначе getChatMember не отвечает). Пусто — бонус выключен.
        admin_ids: Telegram ID администраторов через запятую: им доступна команда /stats.
    """

    bot_token: str
    api_url: str
    internal_api_token: str
    support_contact: str
    docs_offer_url: str | None = None
    docs_privacy_url: str | None = None
    telegram_api_url: str = "https://api.telegram.org"
    healthcheck_url: str = ""
    bonus_channel: str = ""
    admin_ids: str = ""
    model_config = SettingsConfigDict(env_file=BOT_ENV)

    @property
    def bonus_channel_url(self) -> str:
        """Ссылка на канал для кнопки «Открыть канал»."""
        return f"https://t.me/{self.bonus_channel.lstrip('@')}"

    @property
    def admin_id_set(self) -> set[int]:
        """ID администраторов (неразборчивые значения пропускаются)."""
        result: set[int] = set()
        for part in self.admin_ids.split(","):
            part = part.strip()
            if part.lstrip("-").isdigit():
                result.add(int(part))
        return result


settings = Settings()
