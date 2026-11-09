"""Pydantic-схемы ответов API Remnawave."""

from datetime import datetime
from enum import StrEnum

from pydantic import BaseModel, ConfigDict
from pydantic.alias_generators import to_camel


class PanelTag(StrEnum):
    """Метка пользователя в панели: через какой канал он пришёл.

    Поле `tag` в Remnawave — необязательная строка. Жёсткий формат (по памяти о контракте панели:
    заглавные латинские буквы, цифры и подчёркивание, до 16 символов) в открытой документации
    не расписан и не проверялся на живой панели, поэтому значения выбраны так, чтобы проходить
    даже самую строгую такую проверку.

    Attributes:
        BOT: Пришёл через Telegram-бота.
        APP: Пришёл через приложение.
    """

    BOT = "BOT"
    APP = "APP"


class RemnawaveUser(BaseModel):
    """Пользователь панели Remnawave.

    Панель отдаёт поля в camelCase, поэтому alias_generator переводит их в
    snake_case, а `populate_by_name` позволяет создавать модель и по Python-именам.

    Attributes:
        id: Числовой ID в панели; хранится у нас как `User.remnawave_id`.
        short_uuid: Короткий идентификатор, входящий в ссылку подписки.
        username: Имя в панели; у нас строится как `user_{id}`.
        status: Статус из панели (ACTIVE, EXPIRED и т. д.). Панель обновляет
            его не мгновенно, поэтому актуальность подписки надёжнее
            определять по `expire_at`.
        expire_at: Момент окончания подписки.
        subscription_url: Ссылка на подписку для VPN-клиента.
        hwid_device_limit: Личный лимит устройств; None, если задан только общий лимит панели.
        telegram_id: Telegram ID, записанный в карточке пользователя; None, если не задан.
        description: Заметка в карточке пользователя; None, если не задана.
        email: Почта в карточке пользователя; None, если не задана.
        tag: Метка пользователя (`PanelTag` или своя, поставленная вручную); None, если не задана.
    """

    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True)
    id: int
    short_uuid: str
    username: str
    status: str
    expire_at: datetime
    subscription_url: str
    hwid_device_limit: int | None = None
    telegram_id: int | None = None
    description: str | None = None
    email: str | None = None
    tag: str | None = None


class RemnawaveDevice(BaseModel):
    """Устройство (HWID), зарегистрированное в панели у пользователя.

    Поля, кроме `hwid`, панель присылает не всегда (зависит от клиента), поэтому они необязательны.

    Attributes:
        hwid: Идентификатор устройства.
        platform: Платформа клиента (например, windows, android, ios).
        os_version: Версия ОС.
        device_model: Модель устройства.
        created_at: Когда устройство впервые запросило подписку.
    """

    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True)
    hwid: str
    platform: str | None = None
    os_version: str | None = None
    device_model: str | None = None
    created_at: datetime | None = None
