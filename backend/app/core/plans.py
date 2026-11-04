"""Каталог тарифных планов: длительность и цена."""

from dataclasses import dataclass
from enum import StrEnum


class Plan(StrEnum):
    """Идентификаторы тарифов (значения используются в API)."""

    M1 = "1m"
    M3 = "3m"
    M6 = "6m"
    M12 = "12m"


@dataclass(frozen=True)
class PlanInfo:
    """Параметры тарифа.

    Attributes:
        days: Сколько дней подписки даёт тариф.
        price_kopecks: Цена в копейках, чтобы не работать с дробными суммами.
        title: Название для отображения пользователю.
    """

    days: int
    price_kopecks: int
    title: str


PLANS: dict[Plan, PlanInfo] = {
    Plan.M1: PlanInfo(days=30, price_kopecks=12_000, title="1 месяц"),  # 120 ₽
    Plan.M3: PlanInfo(days=90, price_kopecks=33_000, title="3 месяца"),  # 330 ₽
    Plan.M6: PlanInfo(days=180, price_kopecks=60_000, title="6 месяцев"),  # 600 ₽
    Plan.M12: PlanInfo(days=360, price_kopecks=108_000, title="12 месяцев"),  # 1080 ₽
}


class Channel(StrEnum):
    """Канал, через который пользователь платит: от него зависит цена.

    Канал определяет эндпоинт, а не клиент: internal-эндпоинты бота работают как `BOT`,
    публичные эндпоинты приложения — как `APP`. В запросе клиента канала нет.

    Attributes:
        BOT: Telegram-бот.
        APP: Мобильное и десктоп-приложение.
    """

    BOT = "bot"
    APP = "app"


# Цены приложения в копейках; срок и название тарифов общие с ботом (см. PLANS).
APP_PRICES_KOPECKS: dict[Plan, int] = {
    Plan.M1: 22_000,  # 220 ₽
    Plan.M3: 59_000,  # 590 ₽
    Plan.M6: 109_000,  # 1090 ₽
    Plan.M12: 199_000,  # 1990 ₽
}


def price_kopecks(plan: Plan, channel: Channel) -> int:
    """Возвращает цену тарифа в копейках для канала.

    Args:
        plan: Тариф.
        channel: Канал оплаты.

    Returns:
        Цена в копейках: для бота из `PLANS`, для приложения из `APP_PRICES_KOPECKS`.
    """
    if channel == Channel.APP:
        return APP_PRICES_KOPECKS[plan]
    return PLANS[plan].price_kopecks
