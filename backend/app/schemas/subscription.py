"""Pydantic-схемы подписки."""

from datetime import datetime

from pydantic import BaseModel, ConfigDict


class SubscriptionRead(BaseModel):
    """Состояние подписки пользователя для клиента (бота или сайта).

    Строится из `SubscriptionInfo` (`from_attributes`): статус, срок и ссылка
    берутся из панели, остальное считает сервис подписок.

    Attributes:
        status: Статус подписки в панели.
        expire_at: Когда подписка заканчивается.
        subscription_url: Ссылка для импорта в VPN-клиент.
        devices_used: Сколько устройств уже зарегистрировано.
        device_limit: Сколько устройств разрешено.
        days_left: Сколько суток осталось (округление вверх; 0, если подписка истекла).
        plan_title: «Пробный период» или название тарифа последнего оплаченного платежа.
    """

    model_config = ConfigDict(from_attributes=True)

    status: str
    expire_at: datetime
    subscription_url: str
    devices_used: int
    device_limit: int
    days_left: int
    plan_title: str
