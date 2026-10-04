from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from sqlalchemy.ext.asyncio import AsyncSession
from fastapi import Depends
from app.db.session import get_session
from app.services.auth import AuthService
from app.models.user import User
from app.core.exceptions import InvalidToken
from app.core.security import decode_access_token
from app.repositories.user import UserRepository


bearer = HTTPBearer(auto_error=False)



async def get_auth_service(session: AsyncSession = Depends(get_session)) -> AuthService:
    return AuthService(session)



async def get_current_user(credentials: HTTPAuthorizationCredentials|None = Depends(bearer),
                          session: AsyncSession = Depends(get_session)) -> User:

    if credentials is None:
        raise InvalidToken()


    user_id = decode_access_token(credentials.credentials)

    user = await UserRepository(session).get_by_id(user_id)

    if user is None or not user.is_active:
        raise InvalidToken()

    return user