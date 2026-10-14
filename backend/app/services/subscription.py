from datetime import datetime, timezone, timedelta

from app.core.config import Settings
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import TrialAlreadyUsed, SubscriptionNotFound
from app.integrations.remnawave.client import RemnawaveClient
from app.integrations.remnawave.exceptions import RemnawaveConflict
from app.models import User
from app.repositories.user import UserRepository
from app.integrations.remnawave.schemas import RemnawaveUser

class SubscriptionService:

    def __init__(self, session: AsyncSession, remnawave: RemnawaveClient, settings: Settings):

        self.session = session
        self.users = UserRepository(session)
        self.remnawave = remnawave
        self.settings = settings


    async def start_trial(self, user: User) -> RemnawaveUser:


        now = datetime.now(timezone.utc)

        if user.trial_used_at is not None:
            raise TrialAlreadyUsed()


        rw_user = await self.grant_access(user=user, days=self.settings.trial_days)

        await self.users.mark_trial_used(user, now)

        await self.session.commit()

        return rw_user










    async def grant_access(self, user: User, days: int) -> RemnawaveUser:

        now = datetime.now(timezone.utc)

        if user.remnawave_id is None:
            username = f'user_{user.id}'
            try:
                rw_user = await self.remnawave.create_user(username, now + timedelta(days=days), [self.settings.remnawave_squad_uuid])

            except RemnawaveConflict:
                rw_user = await self.remnawave.get_user_by_username(username)

            await self.users.attach_remnawave(user, rw_user.id)


            return rw_user

        rw_user = await self.remnawave.get_user(user.remnawave_id)

        if rw_user.expire_at > now:

            return await self.remnawave.extend(rw_user.id, days)

        return await self.remnawave.update_expire_at(rw_user.id, now + timedelta(days=days))




    async def get_subscription(self, user: User) -> RemnawaveUser:

        if user.remnawave_id is None:
            raise SubscriptionNotFound()

        return await self.remnawave.get_user(user.remnawave_id)







