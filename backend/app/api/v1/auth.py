"""Эндпоинты аутентификации: регистрация, вход, обновление токенов и выход."""

from fastapi import APIRouter, Cookie, Depends, status
from fastapi.responses import Response

from app.api.deps import get_auth_service
from app.core.config import settings
from app.schemas.auth import LoginRequest, RegisterRequest, TokenResponse
from app.services.auth import AuthService

router = APIRouter(prefix="/auth", tags=["auth"])


def set_refresh_cookie(response: Response, refresh_token: str) -> None:
    """Кладёт refresh-токен в httpOnly-cookie.

    Refresh-токен не отдаётся в теле ответа, чтобы он был недоступен JavaScript.
    Cookie ограничена путём `/api/v1/auth` и поэтому не уходит на остальные
    эндпоинты. Флаг `secure` берётся из настроек (выключен для локальной разработки).

    Args:
        response: Ответ, в который добавляется cookie.
        refresh_token: Исходное (не хеш) значение refresh-токена.
    """
    response.set_cookie(
        key="refresh_token",
        value=refresh_token,
        httponly=True,
        secure=settings.cookie_secure,
        samesite="lax",
        path="/api/v1/auth",
        max_age=settings.refresh_token_ttl_days * 24 * 60 * 60,
    )


@router.post("/register", status_code=status.HTTP_201_CREATED, response_model=TokenResponse)
async def register(
    data: RegisterRequest, response: Response, service: AuthService = Depends(get_auth_service)
) -> TokenResponse:
    """Регистрирует пользователя и сразу выдаёт ему токены.

    Access-токен возвращается в теле, refresh-токен — в cookie.

    Raises:
        UserAlreadyExists: Email уже занят (обрабатывается как 409).
    """
    tokens = await service.register(email=data.email, password=data.password)
    set_refresh_cookie(response, tokens.refresh_token)

    return TokenResponse(access_token=tokens.access_token)


@router.post("/login", status_code=status.HTTP_200_OK, response_model=TokenResponse)
async def login(
    data: LoginRequest,
    response: Response,
    service: AuthService = Depends(get_auth_service),
) -> TokenResponse:
    """Проверяет email и пароль и выдаёт новую пару токенов.

    Raises:
        InvalidCredentials: Неверный email/пароль или пользователь заблокирован
            (обрабатывается как 401).
    """
    tokens = await service.login(email=data.email, password=data.password)
    set_refresh_cookie(response, tokens.refresh_token)

    return TokenResponse(access_token=tokens.access_token)


@router.post("/refresh", response_model=TokenResponse)
async def refresh(
    response: Response,
    refresh_token: str | None = Cookie(default=None),
    service: AuthService = Depends(get_auth_service),
) -> TokenResponse:
    """Обменивает refresh-токен из cookie на новую пару токенов.

    Это ротация: использованный refresh-токен отзывается, в cookie ставится новый.

    Raises:
        InvalidToken: Cookie нет, токен неизвестен, отозван или просрочен.
    """
    tokens = await service.refresh(refresh_token)

    set_refresh_cookie(response, tokens.refresh_token)

    return TokenResponse(access_token=tokens.access_token)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
async def logout(
    response: Response,
    refresh_token: str | None = Cookie(default=None),
    service: AuthService = Depends(get_auth_service),
) -> None:
    """Отзывает refresh-токен и удаляет cookie.

    Идемпотентен: отсутствие или неизвестность токена не считается ошибкой.
    Access-токен остаётся действительным до истечения своего срока.
    """
    await service.logout(refresh_token)
    response.delete_cookie(key="refresh_token", path="/api/v1/auth")

    return None
