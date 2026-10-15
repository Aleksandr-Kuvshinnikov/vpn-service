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
    Plan.M1: PlanInfo(days=30, price_kopecks=0, title="1 месяц"),
    Plan.M3: PlanInfo(days=90, price_kopecks=10, title="3 месяца"),
    Plan.M6: PlanInfo(days=180, price_kopecks=15, title="6 месяцев"),
    Plan.M12: PlanInfo(days=360, price_kopecks=25, title="12 месяцев"),
}
