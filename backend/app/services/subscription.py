"""Сервис подписок: выдача и продление доступа через Remnawave."""

from datetime import UTC, datetime, timedelta

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.exceptions import SubscriptionNotFound, TrialAlreadyUsed
from app.core.plans import PLANS, Plan
from app.integrations.remnawave.client import RemnawaveClient
from app.integrations.remnawave.exceptions import RemnawaveConflict
from app.integrations.remnawave.schemas import RemnawaveUser
from app.models import User
from app.repositories.user import UserRepository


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
        self.remnawave = remnawave
        self.settings = settings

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
                )

            except RemnawaveConflict:
                rw_user = await self.remnawave.get_user_by_username(username)

            await self.users.attach_remnawave(user, rw_user.id)

            return rw_user

        rw_user = await self.remnawave.get_user(user.remnawave_id)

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

    async def activate_plan(self, user: User, plan: Plan) -> RemnawaveUser:
        days = PLANS[plan].days

        if user.trial_used_at is None:
            days += self.settings.trial_days
            await self.users.mark_trial_used(user, datetime.now(UTC))

        return await self.grant_access(user, days)
