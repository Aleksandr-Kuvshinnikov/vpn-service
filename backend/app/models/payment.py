from enum import StrEnum
from datetime import datetime
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy import ForeignKey, func, UniqueConstraint, DateTime

from app.db.base import Base


class PaymentStatus(StrEnum):
    PENDING = "pending"
    SUCCEEDED = "succeeded"
    CANCELED = "canceled"



class Payment(Base):
    __tablename__ = "payments"

    id:Mapped[int] = mapped_column(primary_key=True)
    user_id:Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    plan:Mapped[str]
    amount_kopecks:Mapped[int]
    status:Mapped[str] = mapped_column(default=PaymentStatus.PENDING, server_default=PaymentStatus.PENDING.value,)
    provider:Mapped[str]
    provider_payment_id:Mapped[str | None]
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    paid_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    __table_args__ = (UniqueConstraint("provider", "provider_payment_id", name="payments_provider_payment_key"),)