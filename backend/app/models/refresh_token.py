import datetime
from app.db.base import Base
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy import ForeignKey, String, DateTime, func




class Refresh(Base):
    __tablename__ = "refresh_tokens"
    id:Mapped[int] = mapped_column(primary_key=True)
    user_id:Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    token_hash:Mapped[str] = mapped_column(String(64), unique=True)
    expires_at:Mapped[datetime.datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    revoked_at:Mapped[datetime.datetime|None] = mapped_column(DateTime(timezone=True), server_default=func.now())
    created_at:Mapped[datetime.datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
