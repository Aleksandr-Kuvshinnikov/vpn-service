import logging
from dataclasses import dataclass
from datetime import UTC, datetime

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.plans import PLANS, Channel, Plan, price_kopecks
from app.integrations.payments.base import (
    PayerInfo,
    PaymentEvent,
    PaymentMethod,
    PaymentProvider,
    ReturnUrls,
)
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
        subscription_url: Ссылка подписки: её можно скопировать кнопкой в уведомлении.
    """

    telegram_id: int | None
    expire_at: datetime
    subscription_url: str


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

    async def create_payment(
        self,
        user: User,
        plan: Plan,
        channel: Channel = Channel.BOT,
        method: PaymentMethod | None = None,
        client_ip: str | None = None,
    ) -> str:
        """Создаёт платёж за тариф и возвращает ссылку на оплату.

        Вызывается internal-эндпоинтом, когда пользователь выбрал тариф в боте.
        Сначала создаём запись у себя (PENDING), потом регистрируем платёж
        в платёжке и сохраняем её ID — по нему найдём платёж, когда придёт вебхук.
        Подписка здесь НЕ продлевается: только после подтверждения оплаты (handle_event).

        Args:
            user: Кто платит.
            plan: Выбранный тариф.
            channel: Канал оплаты: от него зависят цена и адреса возврата. Задаётся
                эндпоинтом (бот или приложение), а не клиентом.
            method: Способ оплаты, выбранный пользователем; платёжки без выбора его игнорируют.
            client_ip: Настоящий IP клиента приложения (для бота не нужен: у бота
                `freekassa_bot_ip`, адрес сервера бота).

        Returns:
            Ссылка на страницу оплаты.
        """
        info = PLANS[plan]
        payment = await self.payments.create(
            user.id, plan, price_kopecks(plan, channel), self.provider.name, channel
        )
        # Для приложения возвращаем на нейтральные страницы; бот и платёжки без адресов
        # на платёж используют общие адреса из кабинета.
        return_urls = (
            ReturnUrls(success=settings.app_pay_success_url, fail=settings.app_pay_fail_url)
            if channel == Channel.APP
            else None
        )
        created = await self.provider.create_payment(
            payment=payment,
            description=f"Climb — {info.title}",
            return_urls=return_urls,
            payer=self._payer(user, channel, method, client_ip),
        )
        await self.payments.set_provider_payment_id(payment, created.provider_payment_id)
        await self.session.commit()
        return created.confirmation_url

    @staticmethod
    def _payer(
        user: User, channel: Channel, method: PaymentMethod | None, client_ip: str | None
    ) -> PayerInfo:
        """Собирает данные плательщика для платёжки.

        Приложение: настоящая почта пользователя и настоящий IP запроса. Бот: служебная почта
        `<telegram_id>@telegram.org` и адрес сервера бота (`freekassa_bot_ip`). Адреса вроде
        127.0.0.1 платёжка сама заменяет на запасной публичный.
        """
        if channel == Channel.APP:
            return PayerInfo(email=user.email or "", ip=client_ip or "", method=method)
        email = f"{user.telegram_id}@telegram.org" if user.telegram_id else ""
        return PayerInfo(email=email, ip=settings.freekassa_bot_ip, method=method)

    async def handle_event(self, event: PaymentEvent) -> PaidPayment | None:
        """Применяет событие платёжки: отмечает платёж и при оплате продлевает подписку.

        Вызывается публичным эндпоинтом вебхука после того, как платёжка проверила подпись
        и разобрала тело (`parse_webhook`). Защита от двойного продления:
        строка платежа блокируется (get_for_update), и оплата применяется только к
        PENDING (и к CANCELED — см. ниже) — повторный вебхук, одновременный или поздний,
        ничего не меняет: оплаченный платёж больше не обрабатывается.
        Пометка платежа и продление сохраняются одним commit: если продление упало,
        откатывается всё, платёж остаётся в прежнем статусе, и платёжка пришлёт вебхук снова.

        Перед выдачей доступа сумма из вебхука (если платёжка её присылает) сверяется
        с суммой нашего платежа: при расхождении доступ не выдаётся, платёж остаётся
        в прежнем статусе, а в лог пишется ошибка для ручной проверки.

        Поздняя оплата: платёжка может прислать `paid` уже после `expired`/`canceled`,
        когда мы успели отменить платёж. Если сумма совпала, платёж помечается оплаченным,
        доступ выдаётся, а в логе остаётся warning «late payment». Без суммы в вебхуке
        или при несовпадении доступ не выдаётся, это ручная проверка.

        Args:
            event: Событие платёжки с проверенной подписью.

        Returns:
            Данные для уведомления (telegram_id и новая дата окончания), если платёж
            стал оплаченным именно в этом вызове; None, если оплаты не было
            (отмена, повтор, неизвестный платёж, несовпадение суммы).

        Raises:
            RemnawaveError: Не удалось продлить подписку (всё откатится).
        """

        payment = await self.payments.get_for_update(self.provider.name, event.provider_payment_id)

        if payment is None:
            logger.warning("Webhook for unknown payment %s", event.provider_payment_id)
            return None

        if payment.status not in (PaymentStatus.PENDING, PaymentStatus.CANCELED):
            return None

        # Платёжка допускает оплату после истечения срока (expired → paid): деньги списаны,
        # а платёж у нас уже отменён. Такую «позднюю» оплату принимаем, если сумма совпала.
        late = payment.status == PaymentStatus.CANCELED
        if late and event.status != PaymentStatus.SUCCEEDED:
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

        # Для поздней оплаты сумма обязательна: доступ по отменённому платежу выдаём только
        # когда её можно сверить.
        unverifiable = late and event.amount_kopecks is None
        # Меньше нашей цены — отказ. Больше — принимаем: платёжка может добавить комиссию
        # плательщику (FreeKassa: 120 → 127,20), а переплата доступа не обесценивает.
        mismatch = (
            event.amount_kopecks is not None and event.amount_kopecks < payment.amount_kopecks
        )
        if mismatch or unverifiable:
            # Платёжка сообщила об оплате меньшей суммы (подмена или ошибка на её стороне)
            # либо суммы нет вовсе, а платёж уже отменён.
            logger.error(
                "Payment %s paid amount %s kopecks differs from expected %s — needs manual check",
                payment.id,
                event.amount_kopecks,
                payment.amount_kopecks,
            )
            return None

        if late:
            logger.warning("Payment %s: late payment after cancel, granting access", payment.id)
        if event.amount_kopecks is not None and event.amount_kopecks > payment.amount_kopecks:
            logger.warning(
                "Payment %s: paid %s kopecks, expected %s (difference %s) — accepted",
                payment.id,
                event.amount_kopecks,
                payment.amount_kopecks,
                event.amount_kopecks - payment.amount_kopecks,
            )

        user = await self.users.get_by_id(payment.user_id)
        await self.payments.mark_succeeded(payment, datetime.now(UTC))
        rw_user = await self.subscriptions.activate_plan(user, Plan(payment.plan))

        # Копируем значения в обычный объект до commit: после него к ORM-объектам
        # не обращаемся, так что ленивой загрузки не бывает.
        paid = PaidPayment(
            telegram_id=user.telegram_id,
            expire_at=rw_user.expire_at,
            subscription_url=rw_user.subscription_url,
        )

        await self.session.commit()
        return paid
