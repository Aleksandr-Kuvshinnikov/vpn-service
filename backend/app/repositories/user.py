from sqlalchemy.ext.asyncio import AsyncSession
from app.models.user import User
from sqlalchemy import select

from datetime import datetime




class UserRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session


    async def get_by_id(self, user_id: int) -> User|None:
        return await self.session.get(User, user_id)


    async def get_by_email(self, email: str) -> User|None:
        return await self.session.scalar(select(User).where(User.email == email))

    async def create(self, email: str, password_hash: str) -> User:
        user = User(email=email, password_hash=password_hash)
        self.session.add(user)
        await self.session.flush()
        return user


    async def attach_remnawave(self, user: User, remnawave_id: int) -> None:
        user.remnawave_id = remnawave_id
        await self.session.flush()

    async def mark_trial_used(self, user: User, at: datetime) -> None:
        user.trial_used_at = at
        await self.session.flush()


