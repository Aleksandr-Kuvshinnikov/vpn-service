"""Доменные исключения приложения; в HTTP-ответы их переводит `app.api.errors`."""


class AppError(Exception):
    """Базовое исключение приложения."""


class UserAlreadyExists(AppError):
    """Пользователь с таким email уже существует."""


class InvalidCredentials(AppError):
    """Неверная пара email/пароль или пользователь деактивирован."""


class InvalidToken(AppError):
    """Токен отсутствует, невалиден, просрочен или отозван."""


class TrialAlreadyUsed(AppError):
    """Пробный период пользователя уже был активирован."""


class SubscriptionNotFound(AppError):
    """У пользователя нет подписки (он ещё не создан в Remnawave)."""
