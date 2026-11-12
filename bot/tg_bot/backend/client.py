"""HTTP-клиент бота к internal API бэкенда.

Хендлеры бота не делают HTTP-запросы сами — они вызывают методы BackendClient.
Клиент подставляет служебный токен, переводит ошибки HTTP в исключения бота
и превращает JSON-ответы в схемы.
"""

import httpx

from tg_bot.backend.exceptions import (
    BackendError,
    BackendUnavailable,
    ChannelBonusAlreadyGranted,
    SubscriptionNotFound,
    TrialAlreadyUsed,
)
from tg_bot.backend.schemas import (
    PaymentLink,
    PlanCatalog,
    Stats,
    Subscription,
    TelegramUser,
)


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
    ) -> dict | list:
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
            Тело ответа как dict (или list, если эндпоинт отдаёт список).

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

        if resp.status_code == 204 or not resp.content:
            return {}

        return resp.json()

    async def register(self, telegram_id: int, username: str | None = None) -> TelegramUser:
        """Находит или создаёт пользователя бэкенда по Telegram ID.

        Вызывается хендлером /start. По флагам ответа хендлер решает,
        какие кнопки показать в меню. Заодно бэкенд обновляет сохранённый ник:
        None здесь значит «у пользователя нет ника», а не «не знаю».

        Args:
            telegram_id: ID пользователя в Telegram (message.from_user.id).
            username: Ник в Telegram без «@» (message.from_user.username) или None.

        Returns:
            Пользователь с флагами trial_available и has_remnawave_account.

        Raises:
            BackendUnavailable: Бэкенд недоступен.
            BackendError: Неожиданный ответ бэкенда.
        """
        resp = await self._request(
            method="POST",
            path="/internal/telegram/users",
            json={"telegram_id": telegram_id, "username": username},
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

    async def get_plans(self, telegram_id: int) -> PlanCatalog:
        """Возвращает тарифы с ценами и признак доступности оплаты для этого пользователя.

        Вызывается хендлерами кнопки «Тарифы» и выбора тарифа. Цены хранит
        бэкенд, поэтому бот не дублирует их у себя. Telegram ID нужен, потому что на время
        проверки платёжки оплата может быть включена только для части пользователей.

        Args:
            telegram_id: ID пользователя в Telegram.

        Returns:
            Тарифы (код, название, дни, цена в рублях) и флаг `payments_enabled`.

        Raises:
            BackendUnavailable: Бэкенд недоступен.
            BackendError: Неожиданный ответ бэкенда.
        """
        resp = await self._request(
            method="GET", path=f"/internal/telegram/plans?tg_id={telegram_id}"
        )
        return PlanCatalog.model_validate(resp)

    async def create_payment(
        self, telegram_id: int, plan: str, method: str | None = None
    ) -> PaymentLink:
        """Создаёт платёж за тариф и возвращает ссылку на оплату.

        Вызывается хендлером выбора тарифа. Подписка здесь не продлевается:
        это произойдёт, когда платёжка подтвердит оплату, а пользователь получит
        уведомление от бэкенда.

        Args:
            telegram_id: ID пользователя в Telegram.
            plan: Код тарифа из get_plans ("1m", "3m", ...).
            method: Способ оплаты из `payment_methods` каталога ("sbp", "card") или None.

        Returns:
            Ссылка на страницу оплаты.

        Raises:
            BackendUnavailable: Бэкенд или платёжка недоступны.
            BackendError: Неожиданный ответ бэкенда (например, 422 на неизвестный тариф).
        """
        resp = await self._request(
            method="POST",
            path=f"/internal/telegram/{telegram_id}/payments",
            json={"plan": plan} if method is None else {"plan": plan, "method": method},
        )
        return PaymentLink.model_validate(resp)

    async def channel_bonus(self, telegram_id: int) -> Subscription:
        """Выдаёт бонус за подписку на канал (+N дней, один раз).

        Вызывается хендлером «Проверить подписку» после того, как бот убедился через
        getChatMember, что пользователь подписан на канал.

        Args:
            telegram_id: ID пользователя в Telegram.

        Returns:
            Подписка после начисления бонуса.

        Raises:
            ChannelBonusAlreadyGranted: Бонус уже выдавался (409).
            BackendUnavailable: Бэкенд или Remnawave недоступны.
            BackendError: Неожиданный ответ бэкенда.
        """
        resp = await self._request(
            method="POST",
            path=f"/internal/telegram/{telegram_id}/channel-bonus",
            errors={409: ChannelBonusAlreadyGranted},
        )
        return Subscription.model_validate(resp)

    async def stats(self) -> Stats:
        """Возвращает сводку по пользователям для команды /stats.

        Raises:
            BackendUnavailable: Бэкенд недоступен.
            BackendError: Неожиданный ответ бэкенда.
        """
        resp = await self._request(method="GET", path="/internal/telegram/stats")
        return Stats.model_validate(resp)

    async def reset_devices(self, telegram_id: int) -> None:
        """Отключает все устройства пользователя.

        Вызывается хендлером кнопки «Отключить все устройства» после подтверждения.
        Подписка и срок не меняются.

        Args:
            telegram_id: ID пользователя в Telegram.

        Raises:
            SubscriptionNotFound: У пользователя ещё нет подписки (404).
            BackendUnavailable: Бэкенд или Remnawave недоступны.
            BackendError: Неожиданный ответ бэкенда.
        """
        await self._request(
            method="POST",
            path=f"/internal/telegram/{telegram_id}/devices/reset",
            errors={404: SubscriptionNotFound},
        )
