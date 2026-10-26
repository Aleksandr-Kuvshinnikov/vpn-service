"""HTTP-клиент бота к internal API бэкенда.

Хендлеры бота не делают HTTP-запросы сами — они вызывают методы BackendClient.
Клиент подставляет служебный токен, переводит ошибки HTTP в исключения бота
и превращает JSON-ответы в схемы.
"""

import httpx

from tg_bot.backend.exceptions import (
    BackendError,
    BackendUnavailable,
    SubscriptionNotFound,
    TrialAlreadyUsed,
)
from tg_bot.backend.schemas import Subscription, TelegramUser


def create_backend_http(settings) -> httpx.AsyncClient:
    """Создаёт HTTP-клиент для запросов к бэкенду.

    Вызывается один раз в main.py при запуске бота; закрывается там же при остановке.
    Токен X-Service-Token подставляется здесь и уходит в каждом запросе автоматически.

    Args:
        settings: Настройки бота (адрес бэкенда и служебный токен).

    Returns:
        Настроенный httpx.AsyncClient.
    """

    return httpx.AsyncClient(
        base_url=settings.api_url,
        headers={"X-Service-Token": settings.internal_api_token},
        timeout=10.0,
    )


class BackendClient:
    """Клиент internal API бэкенда.

    Передаётся в хендлеры через Dispatcher (dp["backend"]).
    Каждый метод соответствует одному эндпоинту /internal/telegram/*.
    """

    def __init__(self, http: httpx.AsyncClient) -> None:
        """Сохраняет HTTP-клиент.

        Args:
            http: Клиент из create_backend_http; им управляет main.py.
        """

        self.http = http

    async def _request(
        self,
        method: str,
        path: str,
        json: dict | None = None,
        errors: dict[int, type[BackendError]] | None = None,
    ) -> dict:
        """Отправляет запрос к бэкенду и переводит ошибки в исключения бота.

        Один и тот же код ответа значит разное в разных эндпоинтах
        (404 на /subscription — "нет подписки", а на /users — баг в пути),
        поэтому каждый метод сам передаёт ожидаемые коды через errors.

        Args:
            method: HTTP-метод ("GET", "POST").
            path: Путь относительно api_url, например "/internal/telegram/users".
            json: Тело запроса.
            errors: Ожидаемые коды ошибок и исключения для них,
                например {404: SubscriptionNotFound}.

        Returns:
            Тело ответа как dict.

        Raises:
            BackendUnavailable: Сетевая ошибка, таймаут или ответ 5xx.
            BackendError: Код из errors (конкретный подкласс) или любой другой 4xx.
        """

        try:
            resp = await self.http.request(method, path, json=json)

        except (httpx.TimeoutException, httpx.TransportError) as e:
            raise BackendUnavailable(f"Backend request failed: {e!r}") from e

        if resp.status_code >= 400:
            try:
                body = resp.json()

            except ValueError:
                body = {}

            detail = body.get("detail") or resp.text

            if resp.status_code >= 500:
                raise BackendUnavailable(detail)

            if errors and resp.status_code in errors:
                raise errors[resp.status_code](detail)

            raise BackendError(detail)

        return resp.json()

    async def register(self, telegram_id: int) -> TelegramUser:
        """Находит или создаёт пользователя бэкенда по Telegram ID.

        Вызывается хендлером /start. По флагам ответа хендлер решает,
        какие кнопки показать в меню.

        Args:
            telegram_id: ID пользователя в Telegram (message.from_user.id).

        Returns:
            Пользователь с флагами trial_available и has_remnawave_account.

        Raises:
            BackendUnavailable: Бэкенд недоступен.
            BackendError: Неожиданный ответ бэкенда.
        """
        resp = await self._request(
            method="POST",
            path="/internal/telegram/users",
            json={"telegram_id": telegram_id},
        )
        return TelegramUser.model_validate(resp)

    async def start_trial(self, telegram_id: int) -> Subscription:
        """Выдаёт пользователю пробный период.

        Вызывается хендлером кнопки «Пробный период».

        Args:
            telegram_id: ID пользователя в Telegram.

        Returns:
            Созданная подписка со ссылкой для Happ.

        Raises:
            TrialAlreadyUsed: Пробный период уже был использован (409).
            BackendUnavailable: Бэкенд или Remnawave недоступны.
            BackendError: Неожиданный ответ бэкенда.
        """
        resp = await self._request(
            method="POST",
            path=f"/internal/telegram/{telegram_id}/trial",
            errors={409: TrialAlreadyUsed},
        )
        return Subscription.model_validate(resp)

    async def get_subscription(self, telegram_id: int) -> Subscription:
        """Возвращает текущую подписку пользователя.

        Вызывается хендлером кнопки «Моя подписка». Данные актуальные —
        бэкенд берёт их из Remnawave в момент запроса.

        Args:
            telegram_id: ID пользователя в Telegram.

        Returns:
            Подписка: статус, дата окончания и ссылка.

        Raises:
            SubscriptionNotFound: У пользователя ещё нет подписки (404).
            BackendUnavailable: Бэкенд или Remnawave недоступны.
            BackendError: Неожиданный ответ бэкенда.
        """
        resp = await self._request(
            method="GET",
            path=f"/internal/telegram/{telegram_id}/subscription",
            errors={404: SubscriptionNotFound},
        )
        return Subscription.model_validate(resp)
