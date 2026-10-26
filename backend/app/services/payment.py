import logging
from dataclasses import dataclass
from datetime import UTC, datetime

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.plans import PLANS, Plan
from app.integrations.payments.base import PaymentProvider
from app.models import User
from app.models.payment import PaymentStatus
from app.repositories.payment import PaymentRepository
from app.repositories.user import UserRepository
from app.services.subscription import SubscriptionService

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class PaidPayment:
    """Итог успешной оплаты — всё, что нужно, чтобы уведомить пользователя.

    Это обычный неизменяемый объект, а не ORM-модель: нужные значения копируются
    в него ДО commit, поэтому после commit к ORM-объектам обращаться не нужно
    (ни ленивой загрузки, ни зависимости от expire_on_commit).

    Attributes:
        telegram_id: Telegram ID пользователя; None, если он пришёл с сайта и в боте не был.
        expire_at: Новая дата окончания подписки (UTC).
    """

    telegram_id: int | None
    expire_at: datetime


class PaymentService:
    """Оплата тарифов: создание платежей и обработка вебхуков платёжки.

    Работает с любой платёжкой через интерфейс PaymentProvider — какая именно,
    решает зависимость get_payment_provider по настройке payment_provider.
    Подписку продлевает только по вебхуку об успешной оплате.
    """

    def __init__(
        self,
        session: AsyncSession,
        provider: PaymentProvider,
        subscriptions: SubscriptionService,
    ) -> None:
        """Собирает сервис из зависимостей.

        Args:
            session: Сессия текущего запроса. Та же сессия у subscriptions,
                поэтому пометка платежа и продление подписки идут в одной транзакции.
            provider: Платёжка (FakeProvider или настоящая).
            subscriptions: Сервис подписок, для activate_plan.
        """
        self.session = session
        self.payments = PaymentRepository(session)
        self.provider = provider
        self.subscriptions = subscriptions
        self.users = UserRepository(session)

    async def create_payment(self, user: User, plan: Plan) -> str:
        """Создаёт платёж за тариф и возвращает ссылку на оплату.

        Вызывается internal-эндпоинтом, когда пользователь выбрал тариф в боте.
        Сначала создаём запись у себя (PENDING), потом регистрируем платёж
        в платёжке и сохраняем её ID — по нему найдём платёж, когда придёт вебхук.
        Подписка здесь НЕ продлевается: только после подтверждения оплаты (handle_webhook).

        Args:
            user: Кто платит.
            plan: Выбранный тариф.

        Returns:
            Ссылка на страницу оплаты.
        """
        info = PLANS[plan]
        payment = await self.payments.create(user.id, plan, info.price_kopecks, self.provider.name)
        created = await self.provider.create_payment(
            payment=payment, description=f"Climb VPN — {info.title}"
        )
        await self.payments.set_provider_payment_id(payment, created.provider_payment_id)
        await self.session.commit()
        return created.confirmation_url

    async def handle_webhook(self, body: bytes, headers: dict[str, str]) -> PaidPayment | None:
        """Обрабатывает вебхук платёжки: отмечает платёж и при оплате продлевает подписку.

        Вызывается публичным эндпоинтом вебхука. Защита от двойного продления:
        строка платежа блокируется (get_for_update), и обрабатывается только PENDING —
        повторный вебхук, одновременный или поздний, ничего не меняет.
        Пометка платежа и продление сохраняются одним commit: если продление упало,
        откатывается всё, платёж остаётся PENDING, и платёжка пришлёт вебхук снова.

        Args:
            body: Сырое тело запроса (подпись считается по байтам).
            headers: Заголовки запроса.

        Returns:
            Данные для уведомления (telegram_id и новая дата окончания), если платёж
            стал оплаченным именно в этом вызове; None, если оплаты не было
            (отмена, повтор, неизвестный платёж).

        Raises:
            InvalidWebhook: Вебхук не прошёл проверку платёжки.
            RemnawaveError: Не удалось продлить подписку (всё откатится).
        """

        event = await self.provider.parse_webhook(body, headers)

        payment = await self.payments.get_for_update(self.provider.name, event.provider_payment_id)

        if payment is None:
            logger.warning("Webhook for unknown payment %s", event.provider_payment_id)
            return None

        if payment.status != PaymentStatus.PENDING:
            if payment.status == PaymentStatus.CANCELED and event.status == PaymentStatus.SUCCEEDED:
                # Деньги списаны уже после отмены, а доступ мы не выдавали — разбирать вручную.
                logger.error("Payment %s succeeded after cancel — needs manual check", payment.id)
            return None

        if event.status == PaymentStatus.CANCELED:
            await self.payments.mark_canceled(payment)
            await self.session.commit()
            return None

        if event.status != PaymentStatus.SUCCEEDED:
            # Страховка для настоящих платёжек: «в обработке» и прочее оплатой не считаем.
            logger.warning(
                "Webhook for payment %s with non-final status %s ignored", payment.id, event.status
            )
            return None

        user = await self.users.get_by_id(payment.user_id)
        await self.payments.mark_succeeded(payment, datetime.now(UTC))
        rw_user = await self.subscriptions.activate_plan(user, Plan(payment.plan))

        # Копируем значения в обычный объект до commit: после него к ORM-объектам
        # не обращаемся, так что ленивой загрузки не бывает.
        paid = PaidPayment(telegram_id=user.telegram_id, expire_at=rw_user.expire_at)

        await self.session.commit()
        return paid
