import datetime
from app.models.refresh_token import Refresh
from sqlalchemy import select

class RefreshTokenRepository:

    def __init__(self, session) -> None:
        self.session = session


    async def create(self, user_id: int, token_hash: str, expires_at: datetime.datetime) -> Refresh:

        token = Refresh(user_id=user_id, token_hash=token_hash, expires_at=expires_at)

        self.session.add(token)
        self.session.flush()
        return token


    async def get_by_hash(self, token_hash: str) -> Refresh|None:
        return await self.session.scalar(select(Refresh).where(Refresh.token_hash == token_hash))

    async def revoke(self, token: Refresh) -> None:
        token.revoked_at = datetime.datetime.now(datetime.timezone.utc)
        await self.session.flush()
