from fastapi import Depends
from fastapi.requests import Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.exceptions import InvalidToken
from app.core.security import decode_access_token
from app.db.session import get_session
from app.integrations.remnawave.client import RemnawaveClient
from app.models.user import User
from app.repositories.user import UserRepository
from app.services.auth import AuthService
from app.services.subscription import SubscriptionService

bearer = HTTPBearer(auto_error=False)


async def get_auth_service(session: AsyncSession = Depends(get_session)) -> AuthService:
    return AuthService(session)


async def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer),
    session: AsyncSession = Depends(get_session),
) -> User:

    if credentials is None:
        raise InvalidToken()

    user_id = decode_access_token(credentials.credentials)

    user = await UserRepository(session).get_by_id(user_id)

    if user is None or not user.is_active:
        raise InvalidToken()

    return user


def get_remnawave_client(request: Request) -> RemnawaveClient:
    return RemnawaveClient(request.app.state.remnawave_http)


def get_subscription_service(
    session: AsyncSession = Depends(get_session),
    remnawave: RemnawaveClient = Depends(get_remnawave_client),
) -> SubscriptionService:
    return SubscriptionService(session, remnawave, settings)
