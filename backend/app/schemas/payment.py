"""Pydantic-схемы оплаты и каталога тарифов."""

from pydantic import BaseModel

from app.core.plans import Plan


class PaymentCreate(BaseModel):
    """Запрос на создание платежа.

    Attributes:
        plan: Выбранный тариф. Бот присылает {"plan": "1m"}; неизвестный тариф
            отсекается валидацией (422).
    """

    plan: Plan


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
    """

    payments_enabled: bool
    plans: list[PlanRead]
