"""ORM-модели входа по почте: одноразовые коды и журнал попыток для лимитов."""

import datetime

from sqlalchemy import DateTime, Index, String, func
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class EmailLoginCode(Base):
    """Одноразовый код входа, отправленный на почту.

    Сам код не хранится: только его HMAC-хеш с серверным ключом, поэтому из утёкшей
    таблицы код (всего 10⁶ вариантов) без ключа не подобрать.

    Attributes:
        email: Нормализованный адрес, на который отправлен код.
        code_hash: Hex HMAC-SHA256 от «email:код».
        expires_at: Момент, после которого код недействителен.
        attempts: Сколько раз вводили неверный код; на лимите код гасится.
        consumed_at: Когда код использован или заменён новым; None — ещё действует.
    """

    __tablename__ = "email_login_codes"

    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(String(255), index=True)
    code_hash: Mapped[str] = mapped_column(String(64))
    expires_at: Mapped[datetime.datetime] = mapped_column(DateTime(timezone=True))
    attempts: Mapped[int] = mapped_column(default=0, server_default="0")
    consumed_at: Mapped[datetime.datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime.datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


class EmailAuthEvent(Base):
    """Запись о запросе кода или попытке его проверить; по ним считаются лимиты.

    Хранится в БД, а не в памяти: лимиты не сбрасываются перезапуском и не зависят
    от числа воркеров. Старые записи удаляются при очередном запросе кода.

    Attributes:
        kind: «request» (запрос кода) или «verify» (проверка кода).
        email: Нормализованный адрес из запроса.
        ip: IP клиента (после разбора X-Forwarded-For из Caddy).
    """

    __tablename__ = "email_auth_events"
    __table_args__ = (
        Index("email_auth_events_kind_email_idx", "kind", "email", "created_at"),
        Index("email_auth_events_kind_ip_idx", "kind", "ip", "created_at"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    kind: Mapped[str] = mapped_column(String(16))
    email: Mapped[str] = mapped_column(String(255))
    ip: Mapped[str] = mapped_column(String(64))
    created_at: Mapped[datetime.datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
