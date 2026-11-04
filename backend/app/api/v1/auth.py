"""Эндпоинты входа приложения: код на почту, проверка кода, обновление токенов, выход."""

from fastapi import APIRouter, Depends, status

from app.api.deps import get_client_ip, get_email_auth_service, log_client_version
from app.core.config import settings
from app.schemas.auth import (
    EmailCodeRequest,
    EmailCodeVerify,
    OkResponse,
    RefreshRequest,
    TokenResponse,
)
from app.services.auth import TokenPair
from app.services.email_auth import EmailAuthService

router = APIRouter(prefix="/auth", tags=["auth"], dependencies=[Depends(log_client_version)])


def to_response(tokens: TokenPair) -> TokenResponse:
    """Превращает пару токенов в ответ API.

    Args:
        tokens: Пара токенов от сервиса.

    Returns:
        Ответ с токенами и временем жизни access-токена в секундах.
    """
    return TokenResponse(
        access_token=tokens.access_token,
        refresh_token=tokens.refresh_token,
        expires_in=settings.access_token_ttl_minutes * 60,
    )


@router.post("/email/request-code", response_model=OkResponse)
async def request_code(
    data: EmailCodeRequest,
    ip: str = Depends(get_client_ip),
    service: EmailAuthService = Depends(get_email_auth_service),
) -> OkResponse:
    """Отправляет на почту шестизначный код входа.

    Ответ всегда один и тот же и не зависит от того, есть ли у адреса аккаунт.
    Новый запрос заменяет прежний код.

    Raises:
        RateLimited: Не чаще 1 письма в минуту и 5 в час на адрес, 10 в час на IP (429).
        EmailDeliveryUnavailable: Отправка писем не настроена или сбойнула (503).
    """
    await service.request_code(data.email, ip)
    return OkResponse()


@router.post("/email/verify-code", response_model=TokenResponse)
async def verify_code(
    data: EmailCodeVerify,
    ip: str = Depends(get_client_ip),
    service: EmailAuthService = Depends(get_email_auth_service),
) -> TokenResponse:
    """Проверяет код и выдаёт токены; новая почта создаёт нового пользователя.

    Raises:
        InvalidCode: Код неверен, просрочен или исчерпал попытки (400, одно сообщение на всё).
        RateLimited: Больше 50 проверок в час с одного IP (429).
    """
    return to_response(await service.verify_code(data.email, data.code, ip))


@router.post("/refresh", response_model=TokenResponse)
async def refresh(
    data: RefreshRequest, service: EmailAuthService = Depends(get_email_auth_service)
) -> TokenResponse:
    """Обменивает refresh-токен на новую пару; использованный токен отзывается.

    Raises:
        InvalidToken: Токен неизвестен, отозван или просрочен (401).
    """
    return to_response(await service.refresh(data.refresh_token))


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
async def logout(
    data: RefreshRequest, service: EmailAuthService = Depends(get_email_auth_service)
) -> None:
    """Отзывает refresh-токен. Идемпотентен: неизвестный токен не считается ошибкой.

    Access-токен остаётся действительным до истечения своего срока.
    """
    await service.logout(data.refresh_token)
