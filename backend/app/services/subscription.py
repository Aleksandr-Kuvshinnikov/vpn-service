"""Сервис подписок: выдача и продление доступа через Remnawave."""

import logging
import math
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.exceptions import (
    ChannelBonusAlreadyGranted,
    DeviceNotFound,
    SubscriptionNotFound,
    TrialAlreadyUsed,
)
from app.core.plans import PLANS, Plan
from app.integrations.remnawave.client import RemnawaveClient
from app.integrations.remnawave.exceptions import RemnawaveConflict, RemnawaveError
from app.integrations.remnawave.schemas import PanelTag, RemnawaveDevice, RemnawaveUser
from app.models import User
from app.repositories.payment import PaymentRepository
from app.repositories.user import UserRepository

logger = logging.getLogger(__name__)

TRIAL_PLAN_TITLE = "Пробный период"


@dataclass(frozen=True)
class SubscriptionInfo:
    """Подписка пользователя в том виде, в каком её показывают клиенту.

    Собирается из пользователя панели, числа его устройств и истории платежей.

    Attributes:
        status: Статус подписки в панели.
        expire_at: Когда подписка заканчивается.
        subscription_url: Ссылка для импорта в VPN-клиент.
        devices_used: Сколько устройств уже зарегистрировано.
        device_limit: Сколько устройств разрешено.
        days_left: Сколько суток осталось (округление вверх; 0, если подписка истекла).
        plan_title: «Пробный период» или название тарифа последнего оплаченного платежа.
    """

    status: str
    expire_at: datetime
    subscription_url: str
    devices_used: int
    device_limit: int
    days_left: int
    plan_title: str


class SubscriptionService:
    """Бизнес-логика подписок.

    Источник истины по подписке — Remnawave; в нашей БД хранится только связь
    пользователя с записью панели и отметка о пробном периоде. Сервис владеет
    транзакцией: репозитории делают flush, commit выполняется здесь.
    """

    def __init__(self, session: AsyncSession, remnawave: RemnawaveClient, settings: Settings):
        """Создаёт сервис.

        Args:
            session: Сессия БД текущего запроса.
            remnawave: Клиент панели Remnawave.
            settings: Настройки (длительность триала, UUID сквада).
        """
        self.session = session
        self.users = UserRepository(session)
        self.payments = PaymentRepository(session)
        self.remnawave = remnawave
        self.settings = settings

    @staticmethod
    def _panel_description(user: User) -> str:
        """Собирает заметку для карточки пользователя в панели.

        По ней поддержка находит человека в панели: «@nick | id 18», для пользователя
        приложения — «alex@gmail.com | id 18», а без ника и почты — «id 18».
        Здесь `id` — наш ID пользователя (тот же, что в username панели `user_{id}`).
        Почта пишется полностью: поддержка ищет человека по ней в панели. Username панели
        остаётся `user_{id}` (почта в нём недопустима).

        Args:
            user: Пользователь, для которого строится заметка.

        Returns:
            Строка для поля `description`.
        """
        if user.telegram_username:
            return f"@{user.telegram_username} | id {user.id}"
        if user.email and user.telegram_id is None:
            return f"{user.email} | id {user.id}"
        return f"id {user.id}"

    @staticmethod
    def _panel_email(user: User) -> str | None:
        """Почта для поля `email` карточки в панели: только у пользователей приложения."""
        if user.email and user.telegram_id is None:
            return user.email
        return None

    @staticmethod
    def panel_tag(user: User) -> PanelTag:
        """Определяет метку канала для карточки пользователя в панели.

        Есть Telegram ID — человек пришёл через бота (`BOT`), иначе он зарегистрирован
        в приложении по почте (`APP`). Тот же признак использует `_panel_description`.

        Args:
            user: Пользователь, для которого выбирается метка.

        Returns:
            `PanelTag.BOT` или `PanelTag.APP`.
        """
        return PanelTag.BOT if user.telegram_id is not None else PanelTag.APP

    async def start_trial(self, user: User) -> RemnawaveUser:
        """Активирует пробный период пользователя.

        Доступ выдаётся в панели до фиксации отметки в БД. Если панель
        упадёт, отметка не сохранится и пользователь сможет повторить попытку.

        Args:
            user: Пользователь, запросивший триал.

        Returns:
            Пользователь панели с датой окончания триала.

        Raises:
            TrialAlreadyUsed: Пробный период уже использовался.
            RemnawaveError: Ошибка при обращении к панели.
        """
        now = datetime.now(UTC)

        if user.trial_used_at is not None:
            raise TrialAlreadyUsed()

        rw_user = await self.grant_access(user=user, days=self.settings.trial_days)

        await self.users.mark_trial_used(user, now)

        await self.session.commit()

        return rw_user

    async def grant_channel_bonus(self, user: User) -> RemnawaveUser:
        """Выдаёт бонус за подписку на канал: +`channel_bonus_days` к подписке.

        Подписку на канал проверяет бот (через getChatMember), здесь только выдача.
        Бонус один на пользователя. Строка пользователя берётся под блокировку
        (`SELECT … FOR UPDATE`): второе нажатие ждёт первого и затем видит отметку
        `channel_bonus_at`. Доступ в панели выдаётся до отметки в БД: если панель упала,
        отметка не сохранится и пользователь сможет повторить. Если подписки нет,
        `grant_access` создаст её на срок бонуса; действующую продлит от даты окончания.

        Args:
            user: Пользователь бота.

        Returns:
            Пользователь панели с новой датой окончания.

        Raises:
            ChannelBonusAlreadyGranted: Бонус уже выдавался.
            RemnawaveError: Ошибка при обращении к панели.
        """
        now = datetime.now(UTC)
        user = await self.users.lock(user)
        if user.channel_bonus_at is not None:
            raise ChannelBonusAlreadyGranted()

        rw_user = await self.grant_access(user=user, days=self.settings.channel_bonus_days)
        await self.users.mark_channel_bonus(user, now)
        await self.session.commit()
        logger.info(
            "Channel bonus granted: user %s, +%s days, expires %s",
            user.id,
            self.settings.channel_bonus_days,
            rw_user.expire_at.isoformat(),
        )
        return rw_user

    async def grant_access(self, user: User, days: int) -> RemnawaveUser:
        """Выдаёт или продлевает доступ пользователя на указанное число дней.

        Три ветки:
        1. Пользователя нет в панели — создаётся. Идемпотентность обеспечена
           детерминированным username `user_{id}`: если запись уже есть
           (например, прошлый вызов упал до `attach_remnawave`), конфликт
           разрешается поиском по username, дубликат не создаётся.
        2. Подписка действует (`expire_at` в будущем) — срок продлевается
           от текущей даты окончания.
        3. Подписка истекла — новая дата считается от «сейчас», чтобы
           не выдавать доступ «задним числом».

        В карточку пользователя в панели при этом записываются Telegram ID и заметка
        с ником (`_panel_description`): при создании — вместе с пользователем, у
        существующего — отдельным запросом перед продлением. Ошибка этого запроса
        только логируется и продление не блокирует.

        Действие определяется сравнением `expire_at` с текущим временем, а не
        по `status`: статус в панели обновляется с задержкой.

        Args:
            user: Пользователь, которому выдаётся доступ.
            days: На сколько дней выдать или продлить доступ.

        Returns:
            Пользователь панели после изменений.

        Raises:
            RemnawaveError: Ошибка при обращении к панели.
        """
        now = datetime.now(UTC)

        if user.remnawave_id is None:
            username = f"user_{user.id}"
            try:
                rw_user = await self.remnawave.create_user(
                    username,
                    now + timedelta(days=days),
                    [self.settings.remnawave_squad_uuid],
                    device_limit=self.settings.device_limit,
                    telegram_id=user.telegram_id,
                    description=self._panel_description(user),
                    tag=self.panel_tag(user),
                    email=self._panel_email(user),
                )

            except RemnawaveConflict:
                rw_user = await self.remnawave.get_user_by_username(username)

            await self.users.attach_remnawave(user, rw_user.id)

            return rw_user

        rw_user = await self.remnawave.get_user(user.remnawave_id)

        # Сведения о человеке в карточке — удобство для поддержки, а не условие продления:
        # если панель на этот запрос не ответила, срок всё равно нужно продлить.
        try:
            # Метку ставим, только если её нет: заданную вручную в панели не перезаписываем.
            tag = self.panel_tag(user) if rw_user.tag is None else None
            await self.remnawave.update_info(
                rw_user.id,
                user.telegram_id,
                self._panel_description(user),
                tag=tag,
                email=self._panel_email(user),
            )
        except RemnawaveError as e:
            logger.warning("Panel info update for user %s failed: %r", user.id, e)

        if rw_user.expire_at > now:
            return await self.remnawave.extend(rw_user.id, days)

        return await self.remnawave.update_expire_at(rw_user.id, now + timedelta(days=days))

    async def get_subscription(self, user: User) -> RemnawaveUser:
        """Возвращает актуальное состояние подписки из панели.

        Args:
            user: Пользователь, чью подписку нужно получить.

        Returns:
            Пользователь панели со статусом, сроком и ссылкой подписки.

        Raises:
            SubscriptionNotFound: Пользователь ещё не создан в Remnawave.
            RemnawaveError: Ошибка при обращении к панели.
        """
        if user.remnawave_id is None:
            raise SubscriptionNotFound()

        return await self.remnawave.get_user(user.remnawave_id)

    async def describe(self, user: User, rw_user: RemnawaveUser) -> SubscriptionInfo:
        """Дополняет пользователя панели данными для экрана «Моя подписка».

        К статусу, сроку и ссылке добавляются число устройств (запрос к панели),
        лимит устройств, остаток дней и название тарифа (по последнему оплаченному платежу).

        Args:
            user: Наш пользователь (для поиска платежей).
            rw_user: Его запись из панели.

        Returns:
            Готовые к показу данные подписки.

        Raises:
            RemnawaveError: Ошибка при обращении к панели.
        """
        devices_used = await self.remnawave.get_devices_count(rw_user.id)

        # Личный лимит в панели главнее; если он не задан, действует наш общий.
        device_limit = (
            rw_user.hwid_device_limit
            if rw_user.hwid_device_limit is not None
            else self.settings.device_limit
        )

        seconds_left = (rw_user.expire_at - datetime.now(UTC)).total_seconds()
        days_left = max(0, math.ceil(seconds_left / 86400))

        last_payment = await self.payments.get_last_succeeded(user.id)
        if last_payment is None:
            plan_title = TRIAL_PLAN_TITLE
        else:
            try:
                plan_title = PLANS[Plan(last_payment.plan)].title
            except (ValueError, KeyError):
                plan_title = last_payment.plan  # тариф убрали из каталога — покажем его код

        return SubscriptionInfo(
            status=rw_user.status,
            expire_at=rw_user.expire_at,
            subscription_url=rw_user.subscription_url,
            devices_used=devices_used,
            device_limit=device_limit,
            days_left=days_left,
            plan_title=plan_title,
        )

    async def reset_devices(self, user: User) -> None:
        """Отключает все устройства пользователя, освобождая лимит.

        Подписка и срок не меняются: пользователь просто сможет заново подключить
        устройства (полезно, если он сменил телефон или превысил лимит).

        Args:
            user: Пользователь, чьи устройства нужно сбросить.

        Raises:
            SubscriptionNotFound: Пользователь ещё не создан в Remnawave.
            RemnawaveError: Ошибка при обращении к панели.
        """
        if user.remnawave_id is None:
            raise SubscriptionNotFound()

        await self.remnawave.delete_all_devices(user.remnawave_id)

    async def list_devices(self, user: User) -> list[RemnawaveDevice]:
        """Возвращает устройства пользователя.

        Args:
            user: Пользователь, чьи устройства нужны.

        Returns:
            Список устройств из панели; пустой, если подписки ещё не было.

        Raises:
            RemnawaveError: Ошибка при обращении к панели.
        """
        if user.remnawave_id is None:
            return []

        return await self.remnawave.get_devices(user.remnawave_id)

    async def delete_device(self, user: User, hwid: str) -> None:
        """Удаляет одно устройство пользователя.

        Сначала проверяет, что HWID действительно принадлежит этому пользователю: чужие
        устройства по подобранному HWID удалить нельзя.

        Args:
            user: Владелец устройства.
            hwid: HWID удаляемого устройства.

        Raises:
            DeviceNotFound: У пользователя нет такого устройства.
            RemnawaveError: Ошибка при обращении к панели.
        """
        devices = await self.list_devices(user)
        if user.remnawave_id is None or all(d.hwid != hwid for d in devices):
            raise DeviceNotFound()

        await self.remnawave.delete_device(user.remnawave_id, hwid)

    async def get_subscription_info(self, user: User) -> SubscriptionInfo:
        """Возвращает подписку пользователя со всеми данными для показа клиенту.

        Args:
            user: Пользователь, чью подписку нужно получить.

        Returns:
            Подписка с устройствами, остатком дней и названием тарифа.

        Raises:
            SubscriptionNotFound: Пользователь ещё не создан в Remnawave.
            RemnawaveError: Ошибка при обращении к панели.
        """
        rw_user = await self.get_subscription(user)
        return await self.describe(user, rw_user)

    async def activate_plan(self, user: User, plan: Plan) -> RemnawaveUser:
        days = PLANS[plan].days

        if user.trial_used_at is None:
            days += self.settings.trial_days
            await self.users.mark_trial_used(user, datetime.now(UTC))

        return await self.grant_access(user, days)
