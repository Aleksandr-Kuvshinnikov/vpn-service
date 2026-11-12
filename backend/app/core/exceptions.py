"""Доменные исключения приложения; в HTTP-ответы их переводит `app.api.errors`."""


class AppError(Exception):
    """Базовое исключение приложения."""


class InvalidToken(AppError):
    """Токен отсутствует, невалиден, просрочен или отозван."""


class TrialAlreadyUsed(AppError):
    """Пробный период пользователя уже был активирован."""


class ChannelBonusAlreadyGranted(AppError):
    """Бонус за подписку на канал этому пользователю уже выдан."""


class SubscriptionNotFound(AppError):
    """У пользователя нет подписки (он ещё не создан в Remnawave)."""


class DeviceNotFound(AppError):
    """Устройства с таким HWID нет среди устройств пользователя."""


class InvalidCode(AppError):
    """Код входа неверен, просрочен, исчерпал попытки или не запрашивался.

    Причины не различаются, чтобы по ответу нельзя было узнать, есть ли на адрес код.
    """


class RateLimited(AppError):
    """Превышен лимит запросов кода или попыток его проверить.

    Attributes:
        retry_after: Через сколько секунд можно повторить.
    """

    def __init__(self, retry_after: int) -> None:
        """Запоминает время ожидания.

        Args:
            retry_after: Через сколько секунд можно повторить.
        """
        super().__init__(f"Rate limited, retry after {retry_after}s")
        self.retry_after = retry_after


class EmailDeliveryUnavailable(AppError):
    """Отправка писем не настроена или почтовый сервер не принял письмо."""
