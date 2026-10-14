import uuid
import datetime
from app.db.base import Base
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy import ForeignKey, String, DateTime, func, true


class User(Base):
    __tablename__ = 'users'
    id: Mapped[int] = mapped_column(primary_key=True)
    email:Mapped[str] = mapped_column(String(255), unique=True, index=True)
    password_hash:Mapped[str] = mapped_column(String(255))
    remnawave_id:Mapped[int|None] = mapped_column(unique=True)
    is_active:Mapped[bool] = mapped_column(default=True, server_default=true())
    created_at:Mapped[datetime.datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    trial_used_at: Mapped[datetime.datetime | None] = mapped_column(DateTime(timezone=True))
