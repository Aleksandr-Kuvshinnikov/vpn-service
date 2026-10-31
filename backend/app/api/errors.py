"""Обработчики доменных исключений: перевод в HTTP-ответы с единым форматом `detail`."""

import logging

from fastapi import FastAPI, Request, status
from fastapi.responses import JSONResponse

from app.core.exceptions import (
    InvalidCredentials,
    InvalidToken,
    SubscriptionNotFound,
    TrialAlreadyUsed,
    UserAlreadyExists,
)
from app.integrations.payments.exceptions import InvalidWebhook, PaymentProviderError
from app.integrations.remnawave.exceptions import RemnawaveError

logger = logging.getLogger(__name__)


async def user_already_exists_handler(request: Request, exc: UserAlreadyExists) -> JSONResponse:
    """Возвращает 409: пользователь с таким email уже зарегистрирован."""
    return JSONResponse(
        status_code=status.HTTP_409_CONFLICT,
        content={"detail": "User already exists"},
    )


async def invalid_credentials_handler(request: Request, exc: InvalidCredentials) -> JSONResponse:
    """Возвращает 401 при неверной паре email/пароль.

    Сообщение одинаково для «нет такого email», «неверный пароль» и
    «пользователь заблокирован», чтобы не раскрывать, зарегистрирован ли email.
    """
    return JSONResponse(
        status_code=status.HTTP_401_UNAUTHORIZED,
        content={"detail": "Invalid password or email"},
    )


async def invalid_token_handler(request: Request, exc: InvalidToken) -> JSONResponse:
    """Возвращает 401 с заголовком `WWW-Authenticate: Bearer` при плохом токене.

    Одно сообщение на все причины (нет токена, просрочен, отозван), чтобы
    клиент не мог по тексту отличить их друг от друга.
    """
    return JSONResponse(
        status_code=status.HTTP_401_UNAUTHORIZED,
        content={"detail": "Invalid or expired token"},
        headers={"WWW-Authenticate": "Bearer"},
    )


async def trial_already_used(request: Request, exc: TrialAlreadyUsed) -> JSONResponse:
    """Возвращает 409: пробный период уже был активирован."""
    return JSONResponse(
        status_code=status.HTTP_409_CONFLICT, content={"detail": "Trial already used"}
    )


async def subscription_not_found(request: Request, exc: SubscriptionNotFound) -> JSONResponse:
    """Возвращает 404: у пользователя ещё нет подписки в Remnawave."""
    return JSONResponse(
        status_code=status.HTTP_404_NOT_FOUND,
        content={"detail": "Subscription not found"},
    )


async def remnawave_error(request: Request, exc: RemnawaveError) -> JSONResponse:
    """Возвращает 503 на любую ошибку панели Remnawave.

    Подробности пишутся только в лог: клиенту не нужно знать про внутреннюю
    интеграцию, токены и коды ошибок панели.
    """
    logger.error("Remnawave error: %r", exc)
    return JSONResponse(
        status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
        content={"detail": "VPN service temporarily unavailable"},
    )


async def invalid_webhook(request: Request, exc: InvalidWebhook) -> JSONResponse:
    """Возвращает 400 на вебхук, не прошедший проверку (мусор, неверная подпись).

    Причина пишется только в лог: чужому отправителю не стоит объяснять,
    что именно не так (поля, подпись), это помогает подбирать запросы.
    """
    logger.warning("Invalid webhook: %s", exc)
    return JSONResponse(
        status_code=status.HTTP_400_BAD_REQUEST,
        content={"detail": "Invalid webhook"},
    )


async def payment_provider_error(request: Request, exc: PaymentProviderError) -> JSONResponse:
    """Возвращает 502: платёжка не создала платёж.

    Подробности пишутся только в лог: пользователю бота достаточно знать, что оплата
    сейчас недоступна, а тела ответов платёжки могут содержать лишнее.
    """
    logger.error("Payment provider error: %s", exc)
    return JSONResponse(
        status_code=status.HTTP_502_BAD_GATEWAY,
        content={"detail": "Payment provider unavailable"},
    )


def register_exceptions_handlers(app: FastAPI) -> None:
    """Регистрирует все обработчики исключений в приложении.

    Args:
        app: Экземпляр FastAPI, в который добавляются обработчики.
    """
    app.add_exception_handler(UserAlreadyExists, user_already_exists_handler)
    app.add_exception_handler(InvalidCredentials, invalid_credentials_handler)
    app.add_exception_handler(InvalidToken, invalid_token_handler)
    app.add_exception_handler(TrialAlreadyUsed, trial_already_used)
    app.add_exception_handler(SubscriptionNotFound, subscription_not_found)
    app.add_exception_handler(RemnawaveError, remnawave_error)
    app.add_exception_handler(InvalidWebhook, invalid_webhook)
    app.add_exception_handler(PaymentProviderError, payment_provider_error)
