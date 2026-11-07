"""Pydantic-схемы публичного API приложения: профиль, подписка, тарифы, оплата."""

from datetime import datetime

from pydantic import BaseModel

from app.core.plans import Plan
from app.integrations.payments.base import PaymentMethod


class MeRead(BaseModel):
    """Профиль пользователя приложения.

    Attributes:
        id: Наш ID пользователя.
        email: Почта, по которой пользователь вошёл.
        trial_available: Пробный период ещё не использован.
    """

    id: int
    email: str
    trial_available: bool


class AppSubscriptionRead(BaseModel):
    """Подписка для приложения; без подписки поля после `active` пустые.

    Attributes:
        active: Подписка действует: статус ACTIVE и срок не вышел.
        status: Статус в панели; None, если подписки ещё не было.
        expire_at: Когда подписка заканчивается; None, если подписки не было.
        days_left: Сколько суток осталось (0, если истекла или не было).
        subscription_url: Ссылка для добавления в приложение Happ; None, если подписки не было.
        devices_used: Сколько устройств зарегистрировано.
        device_limit: Сколько устройств разрешено.
        plan_title: «Пробный период» или название последнего оплаченного тарифа.
    """

    active: bool
    status: str | None = None
    expire_at: datetime | None = None
    days_left: int = 0
    subscription_url: str | None = None
    devices_used: int = 0
    device_limit: int = 0
    plan_title: str | None = None


class DeviceRead(BaseModel):
    """Устройство пользователя для списка «Мои устройства».

    Attributes:
        id: HWID; по нему устройство удаляется (`DELETE /me/devices/{id}`).
        model: Модель устройства; None, если клиент её не передал.
        os: Платформа и версия ОС одной строкой; None, если не переданы.
        created_at: Когда устройство подключилось впервые; None, если панель не сообщила.
    """

    id: str
    model: str | None = None
    os: str | None = None
    created_at: datetime | None = None


class AppPlanRead(BaseModel):
    """Тариф с ценой приложения.

    Attributes:
        code: Код тарифа; его же приложение присылает при создании платежа.
        title: Название для показа.
        days: Сколько дней подписки даёт тариф.
        price_rub: Цена в целых рублях.
    """

    code: Plan
    title: str
    days: int
    price_rub: int


class AppPlansRead(BaseModel):
    """Каталог тарифов приложения.

    Attributes:
        payments_enabled: Можно ли создавать платежи. Без токена считается осторожно:
            при непустом `APP_PAYMENTS_ONLY_FOR` вернётся False; с токеном — для этого пользователя.
        plans: Тарифы с ценами приложения.
        payment_methods: Способы оплаты на выбор (СБП первым); пусто — выбора нет.
    """

    payments_enabled: bool
    plans: list[AppPlanRead]
    payment_methods: list[PaymentMethod] = []


class AppPaymentCreated(BaseModel):
    """Ответ на создание платежа.

    Attributes:
        pay_url: Страница оплаты; приложение открывает её во внешнем браузере.
    """

    pay_url: str


class AppVersionRead(BaseModel):
    """Сведения о последней версии приложения (из файла релиза).

    Attributes:
        latest: Последняя выпущенная версия, например `0.1.0`.
        min_supported: Версии ниже этой считаются устаревшими (клиент может настоять на обновлении).
        url: Страница, откуда скачать новую версию.
        notes: Что нового (необязательно).
        installer_url: Прямая ссылка на установщик (для обновления внутри приложения).
        sha256: Контрольная сумма установщика.
        size: Размер установщика в байтах.
    """

    latest: str
    min_supported: str
    url: str
    notes: str = ""
    installer_url: str | None = None
    sha256: str | None = None
    size: int | None = None
