from datetime import UTC, datetime, timedelta

from pydantic import BaseModel
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.errors import InvalidToken
from app.core.config import settings
from app.core.exceptions import InvalidCredentials, UserAlreadyExists
from app.core.security import (
    create_access_token,
    generate_refresh_token,
    hash_password,
    hash_refresh_token,
    verify_password,
)
from app.models.user import User
from app.repositories.refresh import RefreshTokenRepository
from app.repositories.user import UserRepository


class TokenPair(BaseModel):
    access_token: str
    refresh_token: str


class AuthService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.users_repo = UserRepository(session)
        self.refresh_tokens_repo = RefreshTokenRepository(session)

    async def register(self, email: str, password: str) -> TokenPair:

        fix_email = email.lower().strip()

        if await self.users_repo.get_by_email(fix_email):
            raise UserAlreadyExists()

        try:
            user_db = await self.users_repo.create(fix_email, password_hash=hash_password(password))

        except IntegrityError:
            await self.session.rollback()
            raise UserAlreadyExists() from None

        tokens = await self.issue_tokens(user_db)
        await self.session.commit()
        return tokens

    async def issue_tokens(self, user: User) -> TokenPair:
        access = create_access_token(user_id=user.id)
        raw = generate_refresh_token()

        expires_at = datetime.now(UTC) + timedelta(days=settings.refresh_token_ttl_days)
        await self.refresh_tokens_repo.create(
            user_id=user.id, token_hash=hash_refresh_token(raw), expires_at=expires_at
        )

        return TokenPair(access_token=access, refresh_token=raw)

    async def login(self, email: str, password: str) -> TokenPair:

        fix_email = email.lower().strip()

        db_user = await self.users_repo.get_by_email(email=fix_email)

        if (
            db_user is None
            or not verify_password(password=password, password_hash=db_user.password_hash)
            or not db_user.is_active
        ):
            raise InvalidCredentials()

        tokens = await self.issue_tokens(db_user)
        await self.session.commit()
        return tokens

    async def refresh(self, raw: str | None) -> TokenPair:

        if raw is None:
            raise InvalidToken()

        token = await self.refresh_tokens_repo.get_by_hash(hash_refresh_token(raw))

        if token is None:
            raise InvalidToken()

        if token.revoked_at is not None or token.expires_at <= datetime.now(UTC):
            raise InvalidToken()

        user = await self.users_repo.get_by_id(token.user_id)

        if user is None or not user.is_active:
            raise InvalidToken()

        await self.refresh_tokens_repo.revoke(token)

        tokens = await self.issue_tokens(user)
        await self.session.commit()

        return tokens

    async def logout(self, raw: str | None) -> None:
        if raw is None:
            return

        token = await self.refresh_tokens_repo.get_by_hash(token_hash=hash_refresh_token(raw))
        if token is None or token.revoked_at is not None:
            return
        await self.refresh_tokens_repo.revoke(token)
        await self.session.commit()
