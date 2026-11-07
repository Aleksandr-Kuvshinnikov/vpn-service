"""Pydantic-схемы оплаты и каталога тарифов."""

from pydantic import BaseModel

from app.core.plans import Plan
from app.integrations.payments.base import PaymentMethod


class PaymentCreate(BaseModel):
    """Запрос на создание платежа.

    Attributes:
        plan: Выбранный тариф. Бот присылает {"plan": "1m"}; неизвестный тариф
            отсекается валидацией (422).
        method: Способ оплаты ("sbp", "card"), если платёжка даёт выбор; без него
            платёжка берёт способ по умолчанию (СБП).
    """

    plan: Plan
    method: PaymentMethod | None = None


class PaymentCreated(BaseModel):
    """Ответ на создание платежа.

    Attributes:
        confirmation_url: Ссылка на страницу оплаты; бот показывает её кнопкой.
    """

    confirmation_url: str


class PlanRead(BaseModel):
    """Тариф для показа пользователю в боте.

    Бот берёт список тарифов отсюда, чтобы не хранить цены у себя.

    Attributes:
        code: Код тарифа ("1m", "3m", ...); его же бот присылает при создании платежа.
        title: Название для кнопки ("1 месяц").
        days: Сколько дней подписки даёт тариф.
        price_rub: Цена в целых рублях.
    """

    code: Plan
    title: str
    days: int
    price_rub: int


class PlansRead(BaseModel):
    """Каталог тарифов и признак того, что оплата сейчас доступна.

    Attributes:
        payments_enabled: Можно ли создавать платежи. Если False, бот показывает цены
            и надпись «Оплата скоро появится» без кнопок оплаты.
        plans: Тарифы с ценами.
        payment_methods: Способы оплаты на выбор (СБП первым); пусто — выбора нет и бот сразу
            создаёт платёж.
    """

    payments_enabled: bool
    plans: list[PlanRead]
    payment_methods: list[PaymentMethod] = []
