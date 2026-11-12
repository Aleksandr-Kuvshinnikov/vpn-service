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
        channel_bonus_available: Бонус за подписку на канал ещё не выдавался.
    """

    id: int
    telegram_id: int
    trial_available: bool
    has_remnawave_account: bool
    channel_bonus_available: bool = True


class Stats(BaseModel):
    """Сводка для /stats (GET /internal/telegram/stats): только счётчики."""

    users: int
    bot_users: int
    app_users: int
    trials: int
    channel_bonuses: int
    with_panel_account: int


class Subscription(BaseModel):
    """Подписка пользователя.

    Приходит из POST /internal/telegram/{id}/trial (BackendClient.start_trial)
    и GET /internal/telegram/{id}/subscription (BackendClient.get_subscription).
    Хендлеры показывают пользователю статус, дату окончания, ссылку, устройства
    и название тарифа.

    Attributes:
        status: Статус в Remnawave: ACTIVE, EXPIRED, DISABLED или LIMITED.
        expire_at: Дата окончания подписки (UTC).
        subscription_url: Ссылка подписки для вставки в Happ.
        devices_used: Сколько устройств уже зарегистрировано.
        device_limit: Сколько устройств разрешено.
        days_left: Сколько суток осталось (0, если подписка истекла).
        plan_title: «Пробный период» или название оплаченного тарифа.
    """

    status: str
    expire_at: datetime
    subscription_url: str
    devices_used: int
    device_limit: int
    days_left: int
    plan_title: str


class Plan(BaseModel):
    """Тариф для кнопки покупки.

    Приходит из GET /internal/telegram/plans (BackendClient.get_plans).
    Цены хранит только бэкенд: бот их не дублирует, а показывает как есть.

    Attributes:
        code: Код тарифа ("1m", "3m", ...); бот присылает его при создании платежа.
        title: Название тарифа ("1 месяц").
        days: Сколько дней подписки даёт тариф.
        price_rub: Цена в целых рублях.
    """

    code: str
    title: str
    days: int
    price_rub: int


class PlanCatalog(BaseModel):
    """Каталог тарифов и признак, что оплата сейчас доступна.

    Приходит из GET /internal/telegram/plans (BackendClient.get_plans).

    Attributes:
        payments_enabled: Можно ли создавать платежи. Если False, бот показывает цены
            без кнопок оплаты и надпись «Оплата скоро появится».
        plans: Тарифы с ценами.
        payment_methods: Способы оплаты на выбор ("sbp", "card"), СБП первым. Пусто — выбора нет,
            платёж создаётся сразу после выбора тарифа.
    """

    payments_enabled: bool
    plans: list[Plan]
    payment_methods: list[str] = []


class PaymentLink(BaseModel):
    """Ссылка на оплату созданного платежа.

    Приходит из POST /internal/telegram/{id}/payments (BackendClient.create_payment).

    Attributes:
        confirmation_url: Страница оплаты; бот показывает её кнопкой «Оплатить».
    """

    confirmation_url: str
