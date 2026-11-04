from datetime import datetime
from enum import StrEnum

from sqlalchemy import DateTime, ForeignKey, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class PaymentStatus(StrEnum):
    """Статус платежа.

    Переходы из PENDING: в SUCCEEDED (оплачен) или CANCELED (отменён). Единственное
    исключение — поздняя оплата: из CANCELED в SUCCEEDED, если платёжка прислала `paid`
    с совпавшей суммой уже после отмены. Обратно в PENDING платёж не возвращается.

    Attributes:
        PENDING: Создан, ждём оплату.
        SUCCEEDED: Оплачен, подписка продлена.
        CANCELED: Отменён: пользователь не оплатил, банк отклонил или истёк срок.
    """

    PENDING = "pending"
    SUCCEEDED = "succeeded"
    CANCELED = "canceled"


class Payment(Base):
    """Платёж за тариф.

    Создаётся со статусом PENDING, когда пользователь выбирает тариф.
    Переходит в SUCCEEDED или CANCELED только по вебхуку от платёжки.

    Платежи — финансовая история: внешний ключ на users без каскада,
    поэтому удалить пользователя с платежами нельзя.

    Attributes:
        user_id: Кто платит.
        plan: Тариф ("1m", "3m", ...); по нему activate_plan определяет число дней.
        amount_kopecks: Сумма на момент создания, в копейках. Фиксируется отдельно
            от PLANS, чтобы смена цен не меняла историю.
        status: Текущий статус, см. PaymentStatus.
        provider: Платёжка, через которую идёт оплата ("fake", "cloudpayments", ...).
        channel: Канал оплаты ("bot" или "app"): от него зависит цена, см. `Channel`.
        provider_payment_id: ID платежа в платёжке. Пуст, пока платёжка не ответила;
            по нему находим платёж при вебхуке. Уникален в паре с provider.
        created_at: Когда создан.
        paid_at: Когда подтверждена оплата.
    """

    __tablename__ = "payments"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    plan: Mapped[str]
    amount_kopecks: Mapped[int]
    status: Mapped[str] = mapped_column(
        default=PaymentStatus.PENDING,
        server_default=PaymentStatus.PENDING.value,
    )
    provider: Mapped[str]
    channel: Mapped[str] = mapped_column(default="bot", server_default="bot")
    provider_payment_id: Mapped[str | None]
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    paid_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    __table_args__ = (
        UniqueConstraint("provider", "provider_payment_id", name="payments_provider_payment_key"),
    )
