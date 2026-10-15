"""ORM-модель refresh-токена."""

import datetime

from sqlalchemy import DateTime, ForeignKey, String, func
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class Refresh(Base):
    """Выданный refresh-токен пользователя.

    Сам токен не хранится — только его SHA-256 хеш. Токены не удаляются, а
    помечаются отозванными, чтобы сохранялась история.

    Attributes:
        token_hash: Hex SHA-256 от исходного токена (64 символа), уникален.
        expires_at: Момент, после которого токен недействителен.
        revoked_at: Когда токен отозван (при ротации или выходе); None — не отозван.
    """

    __tablename__ = "refresh_tokens"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    expires_at: Mapped[datetime.datetime] = mapped_column(DateTime(timezone=True))
    revoked_at: Mapped[datetime.datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime.datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
