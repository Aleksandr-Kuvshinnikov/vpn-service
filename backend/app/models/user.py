"""ORM-модель пользователя."""

import datetime

from sqlalchemy import BigInteger, DateTime, String, func, true
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class User(Base):
    """Пользователь сервиса.

    Данные подписки (статус, срок, ссылка) здесь не хранятся: они живут в
    Remnawave, а у нас лишь ссылка на запись в панели.

    Attributes:
        email: Email в нормализованном виде (нижний регистр, без пробелов), уникален.
        password_hash: Хеш пароля, не сам пароль.
        remnawave_id: ID пользователя в Remnawave; None, пока подписка не создавалась.
        is_active: Признак того, что пользователю разрешён вход.
        trial_used_at: Когда активирован пробный период; None — ещё не использовался.
        telegram_username: Ник в Telegram без «@» (до 32 символов); None, если ника нет или он
            ещё не передавался. Нужен, чтобы поддержка узнавала человека в панели.
        channel_bonus_at: Когда выдан бонус за подписку на канал; None — ещё не выдавался.
            Бонус один на пользователя (строка на telegram_id уникальна), выдача идёт под
            блокировкой строки, поэтому двойное нажатие не даст второй выдачи.
    """

    __tablename__ = "users"
    id: Mapped[int] = mapped_column(primary_key=True)
    telegram_id: Mapped[int | None] = mapped_column(BigInteger, unique=True)
    telegram_username: Mapped[str | None] = mapped_column(String(32))
    email: Mapped[str | None] = mapped_column(String(255), unique=True, index=True)
    password_hash: Mapped[str | None] = mapped_column(String(255))
    remnawave_id: Mapped[int | None] = mapped_column(unique=True)
    is_active: Mapped[bool] = mapped_column(default=True, server_default=true())
    created_at: Mapped[datetime.datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    trial_used_at: Mapped[datetime.datetime | None] = mapped_column(DateTime(timezone=True))
    channel_bonus_at: Mapped[datetime.datetime | None] = mapped_column(DateTime(timezone=True))
