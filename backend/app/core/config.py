"""Настройки приложения, читаемые из переменных окружения и файла `.env`."""

from pathlib import Path

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BASE_DIR = Path(__file__).resolve().parents[3]


ENV_PATH = BASE_DIR / ".env"


class Settings(BaseSettings):
    """Конфигурация приложения.

    Значения берутся из переменных окружения, а при их отсутствии — из `.env`
    в корне репозитория. Лишние переменные игнорируются. Поля без значения
    по умолчанию обязательны: приложение не стартует без них.

    Attributes:
        access_token_ttl_minutes: Время жизни access-токена в минутах.
        refresh_token_ttl_days: Время жизни refresh-токена в днях (и его cookie).
        cookie_secure: Ставить ли cookie с флагом Secure; в разработке по HTTP выключен.
        remnawave_base_url: Базовый URL панели Remnawave.
        remnawave_api_token: Bearer-токен для API панели.
        remnawave_squad_uuid: UUID внутреннего сквада, в который попадают новые пользователи.
        remnawave_timeout: Таймаут запросов к панели, секунды.
        trial_days: Длительность пробного периода в днях.
        internal_api_token: Служебный токен, который бот шлёт в заголовке X-Service-Token.
        payment_provider: Какая платёжка включена ("fake" — только для разработки).
        bot_token: Токен Telegram-бота (тот же, что у бота); бэкенд шлёт им уведомления.
        device_limit: Сколько устройств может подключить один пользователь; передаётся
            в панель при создании пользователя и показывается в боте.
        payments_enabled: Включена ли оплата. По умолчанию выключена: пока нет настоящей
            платёжки, создание платежей отвечает 503, а бот показывает «Оплата скоро появится».
            На обработку вебхуков уже созданных платежей флаг не влияет.
        payments_only_for: Telegram ID через запятую, которым доступна оплата, пока она проверяется
            (например, в sandbox платёжки). Если список не пуст, остальным оплата недоступна, даже
            при `payments_enabled=true`. Пустой список — ограничения нет.
        telegram_api_url: Адрес Telegram Bot API. Меняется, если api.telegram.org недоступен
            с сервера и запросы идут через свой прокси.
        rollypay_api_key: Ключ API кассы RollyPay (заголовок X-API-Key).
        rollypay_signing_secret: Секрет подписи вебхуков кассы RollyPay.
        rollypay_base_url: Адрес RollyPay.
        rollypay_test: Тестовый режим RollyPay: платежи создаются как sandbox и тестовые
            вебхуки принимаются. На сервере должен быть False.
    """

    model_config = SettingsConfigDict(env_file=ENV_PATH, env_file_encoding="utf-8", extra="ignore")

    db_host: str
    db_port: int = 5432
    db_user: str
    db_password: str
    db_name: str
    jwt_secret: str
    jwt_algorithm: str
    access_token_ttl_minutes: int
    refresh_token_ttl_days: int
    cookie_secure: bool = False
    remnawave_base_url: str
    remnawave_api_token: str
    remnawave_squad_uuid: str
    remnawave_timeout: float = 10.0
    trial_days: int = 5
    internal_api_token: str
    payment_provider: str  # без значения по умолчанию: забытый "fake" открыл бы вебхук всем
    bot_token: str
    device_limit: int = 3
    payments_enabled: bool = False
    payments_only_for: str = ""
    telegram_api_url: str = "https://api.telegram.org"
    rollypay_api_key: str = ""
    rollypay_signing_secret: str = ""
    rollypay_base_url: str = "https://rollypay.io"
    rollypay_test: bool = False

    @field_validator("payments_only_for")
    @classmethod
    def check_payments_only_for(cls, value: str) -> str:
        """Проверяет список Telegram ID при старте, а не при первом платеже.

        Опечатка в списке иначе проявилась бы как 500 на экране «Тарифы» у всех пользователей.

        Args:
            value: Строка вида "123, 456" или пустая.

        Returns:
            Исходная строка, если все элементы — целые числа.

        Raises:
            ValueError: В списке есть не число.
        """
        for item in value.split(","):
            if item.strip() and not item.strip().lstrip("-").isdigit():
                raise ValueError("PAYMENTS_ONLY_FOR must be comma-separated Telegram IDs")
        return value

    @property
    def payments_only_for_ids(self) -> frozenset[int]:
        """Telegram ID из `payments_only_for`; пустое множество — ограничения нет."""
        return frozenset(int(i) for i in self.payments_only_for.split(",") if i.strip())

    def payments_allowed_for(self, telegram_id: int | None) -> bool:
        """Можно ли этому пользователю создавать платежи.

        Оплата должна быть включена (`payments_enabled`), а если задан список
        `payments_only_for`, пользователь обязан в нём быть. Пользователь без Telegram ID
        при непустом списке не проходит.

        Args:
            telegram_id: Telegram ID пользователя или None, если он неизвестен.

        Returns:
            True, если оплата для него доступна.
        """
        if not self.payments_enabled:
            return False
        only_for = self.payments_only_for_ids
        return not only_for or telegram_id in only_for

    @property
    def database_url(self) -> str:
        """Собирает асинхронный DSN PostgreSQL (драйвер asyncpg) из полей БД."""
        return (
            f"postgresql+asyncpg://{self.db_user}:{self.db_password}"
            f"@{self.db_host}:{self.db_port}/{self.db_name}"
        )


settings = Settings()
