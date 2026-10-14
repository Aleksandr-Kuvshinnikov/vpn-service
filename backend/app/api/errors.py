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
from app.integrations.remnawave.exceptions import RemnawaveError

logger = logging.getLogger(__name__)


async def user_already_exists_handler(request: Request, exc: UserAlreadyExists) -> JSONResponse:

    return JSONResponse(
        status_code=status.HTTP_409_CONFLICT,
        content={"detail": "User already exists"},
    )


async def invalid_credentials_handler(request: Request, exc: InvalidCredentials) -> JSONResponse:

    return JSONResponse(
        status_code=status.HTTP_401_UNAUTHORIZED,
        content={"detail": "Invalid password or email"},
    )


async def invalid_token_handler(request: Request, exc: InvalidToken) -> JSONResponse:

    return JSONResponse(
        status_code=status.HTTP_401_UNAUTHORIZED,
        content={"detail": "Invalid or expired token"},
        headers={"WWW-Authenticate": "Bearer"},
    )


async def trial_already_used(request: Request, exc: TrialAlreadyUsed) -> JSONResponse:
    return JSONResponse(
        status_code=status.HTTP_409_CONFLICT, content={"detail": "Trial already used"}
    )


async def subscription_not_found(request: Request, exc: SubscriptionNotFound) -> JSONResponse:
    return JSONResponse(
        status_code=status.HTTP_404_NOT_FOUND,
        content={"detail": "Subscription not found"},
    )


async def remnawave_error(request: Request, exc: RemnawaveError) -> JSONResponse:
    logger.error("Remnawave error: %r", exc)
    return JSONResponse(
        status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
        content={"detail": "VPN service temporarily unavailable"},
    )


def register_exceptions_handlers(app: FastAPI) -> None:
    app.add_exception_handler(UserAlreadyExists, user_already_exists_handler)
    app.add_exception_handler(InvalidCredentials, invalid_credentials_handler)
    app.add_exception_handler(InvalidToken, invalid_token_handler)
    app.add_exception_handler(TrialAlreadyUsed, trial_already_used)
    app.add_exception_handler(SubscriptionNotFound, subscription_not_found)
    app.add_exception_handler(RemnawaveError, remnawave_error)
