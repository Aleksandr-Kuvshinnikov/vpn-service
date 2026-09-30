import datetime
from app.models.refresh_token import Refresh
from pydantic import BaseModel


class RefreshTokenRepository:

    def __init__(self, session) -> None:
        self.session = session


    async def create(self, user_id: int, token_hash: str, expires_at: datetime.datetime) -> Refresh:

        token = Refresh(user_id=user_id, token_hash=token_hash, expires_at=expires_at)

        self.session.add(token)
        self.session.flush()
        return token



