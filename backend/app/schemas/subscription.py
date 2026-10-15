"""Pydantic-схемы подписки."""

from datetime import datetime

from pydantic import BaseModel, ConfigDict


class SubscriptionRead(BaseModel):
    """Состояние подписки пользователя для клиента.

    Строится из `RemnawaveUser` (`from_attributes`), отдавая только нужные поля.

    Attributes:
        status: Статус подписки в панели.
        expire_at: Когда подписка заканчивается.
        subscription_url: Ссылка для импорта в VPN-клиент.
    """

    model_config = ConfigDict(from_attributes=True)

    status: str
    expire_at: datetime
    subscription_url: str
