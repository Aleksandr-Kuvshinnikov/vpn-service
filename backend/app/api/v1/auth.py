from fastapi import APIRouter, status, Depends, Cookie
from fastapi.responses import Response
from app.schemas.auth import TokenResponse, RegisterRequest, LoginRequest
from app.core.config import settings
from app.api.deps import get_auth_service
from app.services.auth import AuthService, TokenPair

router = APIRouter(prefix='/auth', tags=['auth'])


def set_refresh_cookie(response: Response, refresh_token: str) -> None:

    response.set_cookie(
        key='refresh_token',
        value=refresh_token,
        httponly=True,
        secure=settings.cookie_secure,
        samesite='lax',
        path='/api/v1/auth',
        max_age=settings.refresh_token_ttl_days * 24 * 60 * 60,
    )



@router.post('/register', status_code=status.HTTP_201_CREATED, response_model=TokenResponse)
async def register(
        data: RegisterRequest,
        response: Response,
        service: AuthService = Depends(get_auth_service)
) -> TokenResponse:
    tokens = await service.register(email=data.email, password=data.password)
    set_refresh_cookie(response, tokens.refresh_token)

    return TokenResponse(access_token=tokens.access_token)





@router.post('/login', status_code=status.HTTP_200_OK, response_model=TokenResponse)
async def login(
    data: LoginRequest,
    response: Response,
    service: AuthService = Depends(get_auth_service),
) -> TokenResponse:

    tokens = await service.login(email= data.email, password=data.password)
    set_refresh_cookie(response, tokens.refresh_token)

    return TokenResponse(access_token=tokens.access_token)



@router.post("/refresh", response_model=TokenResponse)
async def refresh(
    response: Response,
    refresh_token: str | None = Cookie(default=None),
    service: AuthService = Depends(get_auth_service),
) -> TokenResponse:

    tokens = await service.refresh(refresh_token)

    set_refresh_cookie(response, tokens.refresh_token)

    return TokenResponse(access_token=tokens.access_token)

@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
async def logout(
    response: Response,
    refresh_token: str | None = Cookie(default=None),
    service: AuthService = Depends(get_auth_service),
) -> None:

    await service.logout(refresh_token)
    response.delete_cookie(key="refresh_token", path="/api/v1/auth")

    return None


