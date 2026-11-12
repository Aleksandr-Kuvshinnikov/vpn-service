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
        app_payments_only_for: Почты через запятую, которым доступна оплата в приложении, пока
            она проверяется. Как `payments_only_for`, но для канала app: если список не пуст,
            остальным оплата недоступна, даже при `payments_enabled=true`.
        app_pay_success_url: Куда платёжка возвращает после успешной оплаты в приложении.
        app_pay_fail_url: Куда платёжка возвращает после неудачной оплаты в приложении.
        email_code_secret: Отдельный секретный ключ для HMAC кодов входа. Если пусто, ключ
            берётся из `jwt_secret`; на сервере задаётся отдельный.
        app_env: «dev» или «prod». ConsoleEmailSender (код в лог) работает только в dev.
        email_sender: Как отправлять письма с кодами: «console» (dev), «smtp», «unisender»
            (HTTPS API Unisender Go) или «postbox» (HTTPS API Yandex Cloud Postbox).
            Пусто — отправка не настроена, вход по почте отвечает 503.
        smtp_host: SMTP-сервер для писем.
        smtp_port: Порт SMTP-сервера.
        smtp_user: Логин SMTP; пусто — без авторизации.
        smtp_password: Пароль SMTP.
        smtp_from: Адрес отправителя писем.
        smtp_security: «starttls» (порт 587) или «ssl» (порт 465).
        smtp_timeout: Таймаут SMTP, секунды.
        unisender_api_key: Ключ API Unisender Go (секрет).
        unisender_from_email: Адрес отправителя, подтверждённый в Unisender Go.
        unisender_from_name: Имя отправителя.
        unisender_base_url: Адрес API Unisender Go (по умолчанию goapi.unisender.ru).
        unisender_timeout: Таймаут запроса к Unisender Go, секунды.
        postbox_access_key_id: Идентификатор статического ключа сервисного аккаунта Postbox.
        postbox_secret_access_key: Секретная часть статического ключа (секрет).
        postbox_from_email: Адрес отправителя, подтверждённый в Postbox.
        postbox_from_name: Имя отправителя.
        postbox_endpoint: Адрес API Postbox.
        postbox_timeout: Таймаут запроса к Postbox, секунды.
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
    remnawave_base_url: str
    remnawave_api_token: str
    remnawave_squad_uuid: str
    remnawave_timeout: float = 10.0
    trial_days: int = 5
    channel_bonus_days: int = 5
    internal_api_token: str
    payment_provider: str  # без значения по умолчанию: забытый "fake" открыл бы вебхук всем
    bot_token: str
    device_limit: int = 3
    payments_enabled: bool = False
    payments_only_for: str = ""
    app_payments_only_for: str = ""
    app_pay_success_url: str = "https://makefuture.space/paid"
    app_pay_fail_url: str = "https://makefuture.space/paid-fail"
    email_code_secret: str = ""
    app_env: str = "prod"
    app_release_file: str = "/etc/vpn-release/app_release.json"
    email_sender: str = ""
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_user: str = ""
    smtp_password: str = ""
    smtp_from: str = ""
    smtp_security: str = "starttls"
    smtp_timeout: float = 6.0
    unisender_api_key: str = ""
    unisender_from_email: str = ""
    unisender_from_name: str = "Climb"
    unisender_base_url: str = "https://goapi.unisender.ru"
    unisender_timeout: float = 6.0
    postbox_access_key_id: str = ""
    postbox_secret_access_key: str = ""
    postbox_from_email: str = "no-reply@makefuture.space"
    postbox_from_name: str = "Climb"
    postbox_endpoint: str = "https://postbox.cloud.yandex.net"
    postbox_timeout: float = 6.0
    telegram_api_url: str = "https://api.telegram.org"
    rollypay_api_key: str = ""
    rollypay_signing_secret: str = ""
    rollypay_base_url: str = "https://rollypay.io"
    rollypay_test: bool = False
    freekassa_merchant_id: str = ""
    freekassa_api_key: str = ""
    freekassa_secret2: str = ""
    freekassa_api_url: str = "https://api.fk.life/v1"
    freekassa_bot_ip: str = "94.228.166.215"
    freekassa_allowed_ips: str = "168.119.157.136,168.119.60.227,178.154.197.79,51.250.54.238"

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

    @field_validator("app_payments_only_for")
    @classmethod
    def check_app_payments_only_for(cls, value: str) -> str:
        """Проверяет список почт при старте: каждый элемент должен содержать «@».

        Args:
            value: Строка вида "a@example.com, b@example.com" или пустая.

        Returns:
            Исходная строка, если все элементы похожи на адреса.

        Raises:
            ValueError: В списке есть элемент без «@».
        """
        for item in value.split(","):
            if item.strip() and "@" not in item:
                raise ValueError("APP_PAYMENTS_ONLY_FOR must be comma-separated e-mail addresses")
        return value

    @property
    def app_payments_only_for_emails(self) -> frozenset[str]:
        """Почты из `app_payments_only_for` в нижнем регистре; пусто — без ограничения."""
        items = (i.strip().lower() for i in self.app_payments_only_for.split(","))
        return frozenset(i for i in items if i)

    def app_payments_allowed_for(self, email: str | None) -> bool:
        """Можно ли пользователю приложения создавать платежи.

        Оплата должна быть включена (`payments_enabled`), а если задан список
        `app_payments_only_for`, почта пользователя обязана в нём быть.

        Args:
            email: Нормализованная почта пользователя или None (аноним).

        Returns:
            True, если оплата для него доступна.
        """
        if not self.payments_enabled:
            return False
        only_for = self.app_payments_only_for_emails
        return not only_for or (email is not None and email.lower() in only_for)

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
