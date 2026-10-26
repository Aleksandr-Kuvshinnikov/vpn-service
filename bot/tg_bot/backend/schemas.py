from datetime import datetime

from pydantic import BaseModel


class TelegramUser(BaseModel):
    """Пользователь бота.

    Приходит из POST /internal/telegram/users (BackendClient.register).
    Хендлер /start по флагам решает, какие кнопки показать в меню.

    Attributes:
        id: ID пользователя в БД бэкенда.
        telegram_id: ID пользователя в Telegram.
        trial_available: Пробный период ещё не использован — показываем кнопку триала.
        has_remnawave_account: Есть запись в панели (подписка была или есть).
            Активна ли она сейчас — этот флаг не говорит.
    """

    id: int
    telegram_id: int
    trial_available: bool
    has_remnawave_account: bool


class Subscription(BaseModel):
    """Подписка пользователя.

    Приходит из POST /internal/telegram/{id}/trial (BackendClient.start_trial)
    и GET /internal/telegram/{id}/subscription (BackendClient.get_subscription).
    Хендлеры показывают пользователю статус, дату окончания и ссылку.

    Attributes:
        status: Статус в Remnawave: ACTIVE, EXPIRED, DISABLED или LIMITED.
        expire_at: Дата окончания подписки (UTC).
        subscription_url: Ссылка подписки для вставки в Happ.
    """

    status: str
    expire_at: datetime
    subscription_url: str
