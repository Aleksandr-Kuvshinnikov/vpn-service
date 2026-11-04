from datetime import datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.payment import Payment, PaymentStatus


class PaymentRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def create(
        self, user_id: int, plan: str, amount_kopecks: int, provider: str, channel: str = "bot"
    ) -> Payment:
        """Создаёт платёж в статусе PENDING.

        Вызывается первым шагом PaymentService.create_payment — до обращения
        к платёжке, чтобы у нас всегда была запись о платеже, даже если
        платёжка не ответит. flush нужен, чтобы сразу получить id платежа.

        Args:
            user_id: Кто платит.
            plan: Тариф ("1m", "3m", ...).
            amount_kopecks: Сумма к оплате в копейках, фиксируется на момент создания.
            provider: Имя платёжки ("fake", ...).
            channel: Канал оплаты ("bot" или "app").

        Returns:
            Новый платёж с заполненным id и без provider_payment_id.
        """

        payment = Payment(
            user_id=user_id,
            plan=plan,
            amount_kopecks=amount_kopecks,
            provider=provider,
            channel=channel,
        )
        self.session.add(payment)
        await self.session.flush()
        return payment

    async def set_provider_payment_id(self, payment: Payment, provider_payment_id: str) -> None:
        """Сохраняет ID платежа, выданный платёжкой.

        Вызывается в PaymentService.create_payment сразу после ответа платёжки.
        По этому ID потом находим платёж, когда приходит вебхук.
        flush сразу проверяет уникальность пары (provider, provider_payment_id).

        Args:
            payment: Платёж, созданный через create.
            provider_payment_id: ID платежа на стороне платёжки.

        Raises:
            IntegrityError: Такой ID у этой платёжки уже есть в базе.
        """

        payment.provider_payment_id = provider_payment_id

        await self.session.flush()

    async def get_for_update(self, provider: str, provider_payment_id: str) -> Payment | None:
        """Находит платёж по ID платёжки и блокирует его строку до конца транзакции.

        Вызывается первым делом в PaymentService.handle_event. Блокировка
        (SELECT ... FOR UPDATE) защищает от двойной обработки: если платёжка
        прислала один вебхук дважды одновременно, второй запрос будет ждать,
        пока первый не сделает commit, и потом увидит уже обработанный платёж.
        Поэтому вызывать только внутри транзакции, которая закончится commit/rollback.

        Args:
            provider: Имя платёжки (ID уникален только в её пределах).
            provider_payment_id: ID платежа на стороне платёжки.

        Returns:
            Заблокированный платёж или None, если такого нет.
        """

        stmt = (
            select(Payment)
            .where(
                Payment.provider == provider,
                Payment.provider_payment_id == provider_payment_id,
            )
            .with_for_update()
        )
        return await self.session.scalar(stmt)

    async def get_last_succeeded(self, user_id: int) -> Payment | None:
        """Возвращает последний оплаченный платёж пользователя.

        Нужен, чтобы показать в «Моей подписке» название тарифа: по нему видно,
        платил ли пользователь вообще или сидит на пробном периоде.

        Args:
            user_id: Чей платёж ищем.

        Returns:
            Платёж в статусе SUCCEEDED с самой поздней датой оплаты или None, если
            оплаченных платежей нет.
        """
        stmt = (
            select(Payment)
            .where(Payment.user_id == user_id, Payment.status == PaymentStatus.SUCCEEDED)
            .order_by(Payment.paid_at.desc())
            .limit(1)
        )
        return await self.session.scalar(stmt)

    async def mark_succeeded(self, payment: Payment, at: datetime) -> None:
        """Помечает платёж оплаченным.

        Вызывается в PaymentService.handle_event, когда платёжка сообщила об оплате,
        в той же транзакции, что и продление подписки (activate_plan).
        Время передаётся снаружи, чтобы его определял сервис.

        Args:
            payment: Платёж в статусе PENDING, полученный через get_for_update.
            at: Момент подтверждения оплаты (UTC).
        """

        payment.status = PaymentStatus.SUCCEEDED
        payment.paid_at = at
        await self.session.flush()

    async def mark_canceled(self, payment: Payment) -> None:
        """Помечает платёж отменённым.

        Вызывается в PaymentService.handle_event, когда платёжка сообщила об отмене:
        пользователь не оплатил, банк отклонил или истёк срок. Подписка не меняется.

        Args:
            payment: Платёж в статусе PENDING, полученный через get_for_update.
        """
        payment.status = PaymentStatus.CANCELED
        await self.session.flush()
