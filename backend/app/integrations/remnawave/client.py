"""Асинхронный HTTP-клиент панели Remnawave и фабрика для него."""

from datetime import UTC, datetime

import httpx

from app.core.config import Settings
from app.integrations.remnawave.exceptions import (
    RemnawaveAuthError,
    RemnawaveConflict,
    RemnawaveError,
    RemnawaveNotFound,
    RemnawaveUnavailable,
)
from app.integrations.remnawave.schemas import RemnawaveDevice, RemnawaveUser


def create_remnawave_http(settings: Settings) -> httpx.AsyncClient:
    """Создаёт настроенный httpx-клиент для обращения к API Remnawave.

    Базовый URL, Bearer-токен и таймаут берутся из настроек, поэтому
    `RemnawaveClient` работает только с относительными путями.

    Args:
        settings: Настройки приложения.

    Returns:
        Незакрытый `httpx.AsyncClient`; закрывать его должен владелец (lifespan).
    """
    return httpx.AsyncClient(
        base_url=settings.remnawave_base_url,
        headers={"Authorization": f"Bearer {settings.remnawave_api_token}"},
        timeout=settings.remnawave_timeout,
    )


class RemnawaveClient:
    """Тонкая обёртка над REST API Remnawave.

    Не содержит бизнес-логики: переводит вызовы в HTTP-запросы, а ответы
    панели — в `RemnawaveUser`. Все ошибки панели и сети приводятся к
    исключениям из `app.integrations.remnawave.exceptions`, чтобы сервисы
    не зависели от httpx.
    """

    def __init__(self, http: httpx.AsyncClient) -> None:
        """Сохраняет готовый HTTP-клиент.

        Args:
            http: Клиент из `create_remnawave_http`; передаётся снаружи,
                чтобы его можно было подменить в тестах.
        """
        self._http = http

    async def _request(self, method: str, path: str, json: dict | None = None) -> dict:
        """Выполняет запрос к панели и возвращает содержимое поля `response`.

        Единая точка обработки ошибок: статус и `errorCode` из тела ответа
        отображаются на типизированные исключения. Ответы 5xx и сетевые сбои
        считаются недоступностью панели, а не ошибкой запроса.

        Args:
            method: HTTP-метод.
            path: Путь относительно базового URL клиента.
            json: Тело запроса, если оно нужно.

        Returns:
            Содержимое поля `response` из JSON-ответа панели.

        Raises:
            RemnawaveUnavailable: Таймаут, сетевая ошибка или ответ 5xx.
            RemnawaveAuthError: Панель ответила 401 или 403 (неверный токен).
            RemnawaveNotFound: Панель ответила 404.
            RemnawaveConflict: Панель вернула 400 с errorCode A019.
            RemnawaveError: Прочие 4xx или ответ неожиданного формата.
        """
        try:
            resp = await self._http.request(method, path, json=json)

        except (httpx.TimeoutException, httpx.TransportError) as e:
            raise RemnawaveUnavailable(f"Remnawave request failed: {e!r}") from e

        if resp.status_code >= 400:
            try:
                body = resp.json()

            except ValueError:
                body = {}

            message = body.get("message") or resp.text
            error_code = body.get("errorCode")
            details = body.get("errors")
            if details:
                message = f"{message}: {details}"

            if resp.status_code in (401, 403):
                raise RemnawaveAuthError(message)

            if resp.status_code == 404:
                raise RemnawaveNotFound(message)

            if resp.status_code == 400 and error_code == "A019":
                raise RemnawaveConflict(message)

            if resp.status_code >= 500:
                raise RemnawaveUnavailable(message)

            raise RemnawaveError(message)

        try:
            return resp.json()["response"]

        except (ValueError, KeyError) as e:
            raise RemnawaveError("Unexpected response format from Remnawave") from e

    async def get_user(self, user_id: int) -> RemnawaveUser:
        """Возвращает пользователя панели по его ID.

        Args:
            user_id: ID пользователя в Remnawave.

        Returns:
            Пользователь из панели.

                            Raises:
                                RemnawaveNotFound: Пользователь не найден в панели.
                                RemnawaveUnavailable: Панель недоступна.
        """
        data = await self._request("GET", f"/api/users/{user_id}")
        return RemnawaveUser.model_validate(data)

    async def get_user_by_username(self, username: str) -> RemnawaveUser:
        """Возвращает пользователя панели по username.

        Нужен для идемпотентности: username детерминированно строится из ID
        пользователя (`user_{id}`), поэтому уже созданного в панели
        пользователя можно найти без хранения его ID в панели отдельно.

        Args:
            username: Username в Remnawave.

        Returns:
            Пользователь из панели.

        Raises:
            RemnawaveNotFound: Пользователь с таким username не найден.
            RemnawaveUnavailable: Панель недоступна.
        """
        user_data = await self._request("GET", f"/api/users/by-username/{username}")
        return RemnawaveUser.model_validate(user_data)

    async def create_user(
        self,
        username: str,
        expire_at: datetime,
        squad_uuids: list[str],
        device_limit: int | None = None,
        telegram_id: int | None = None,
        description: str | None = None,
        tag: str | None = None,
        email: str | None = None,
    ) -> RemnawaveUser:
        """Создаёт пользователя в панели с заданным сроком подписки.

        Дата передаётся в UTC в формате с суффиксом `Z`, как ожидает панель.
        Повторное создание с тем же username панель отклоняет, что позволяет
        вызывающему коду безопасно повторять операцию.

        Args:
            username: Username в панели (для идемпотентности — `user_{id}`).
            expire_at: Дата окончания подписки; должна быть timezone-aware,
                иначе `astimezone` сочтёт её локальной.
            squad_uuids: UUID внутренних сквадов, к которым привязывается пользователь.
            device_limit: Сколько устройств (HWID) может подключить пользователь.
                Если не указан, поле не отправляется, и действует общий лимит панели.
            telegram_id: Telegram ID пользователя; панель показывает его в карточке.
                Если не указан, поле не отправляется.
            description: Заметка в карточке пользователя (у нас — ник и наш ID).
                Если не указана, поле не отправляется.
            tag: Метка канала (`PanelTag`: BOT или APP). Если не указана, поле не отправляется.
            email: Полная почта пользователя приложения для карточки в панели.
                Если не указана, поле не отправляется.

        Returns:
            Созданный пользователь.

        Raises:
            RemnawaveConflict: Пользователь с таким username уже существует.
            RemnawaveAuthError: Неверный токен панели.
            RemnawaveUnavailable: Панель недоступна.
        """
        expire_at_str = expire_at.astimezone(UTC).isoformat().replace("+00:00", "Z")
        body: dict = {
            "username": username,
            "expireAt": expire_at_str,
            "activeInternalSquads": squad_uuids,
        }
        if device_limit is not None:
            body["hwidDeviceLimit"] = device_limit
        if telegram_id is not None:
            body["telegramId"] = telegram_id
        if description is not None:
            body["description"] = description
        if tag is not None:
            body["tag"] = tag
        if email is not None:
            body["email"] = email

        new_user = await self._request("POST", "/api/users", json=body)

        return RemnawaveUser.model_validate(new_user)

    async def update_info(
        self,
        user_id: int,
        telegram_id: int | None,
        description: str | None,
        tag: str | None = None,
        email: str | None = None,
    ) -> RemnawaveUser:
        """Обновляет в панели Telegram ID, заметку и метку пользователя.

        Нужна, чтобы у пользователей, созданных до появления привязки, в карточке
        тоже были Telegram ID и ник. Поле, для которого передан None, не отправляется
        и в панели остаётся как было (а не очищается).

        Args:
            user_id: ID пользователя в Remnawave.
            telegram_id: Telegram ID или None, если менять не нужно.
            description: Заметка в карточке или None, если менять не нужно.
            tag: Метка канала или None, если менять не нужно.
            email: Почта или None, если менять не нужно.

        Returns:
            Обновлённый пользователь из панели.

        Raises:
            RemnawaveNotFound: Пользователь не найден в панели.
            RemnawaveUnavailable: Панель недоступна.
        """
        body: dict = {"id": user_id}
        if telegram_id is not None:
            body["telegramId"] = telegram_id
        if description is not None:
            body["description"] = description
        if tag is not None:
            body["tag"] = tag
        if email is not None:
            body["email"] = email

        data = await self._request("PATCH", "/api/users", json=body)

        return RemnawaveUser.model_validate(data)

    async def get_devices_count(self, user_id: int) -> int:
        """Возвращает, сколько устройств (HWID) сейчас зарегистрировано у пользователя.

        Панель запоминает устройство, когда оно впервые запрашивает подписку
        (клиент Happ передаёт свой HWID в заголовке). Число нужно, чтобы показать
        пользователю «Устройства: 2 из 3».

        Args:
            user_id: ID пользователя в Remnawave.

        Returns:
            Количество зарегистрированных устройств.

        Raises:
            RemnawaveNotFound: Пользователь не найден в панели.
            RemnawaveUnavailable: Панель недоступна.
        """
        data = await self._request("GET", f"/api/hwid/devices/{user_id}")
        return int(data["total"])

    async def get_devices(self, user_id: int) -> list[RemnawaveDevice]:
        """Возвращает устройства (HWID), зарегистрированные у пользователя.

        Args:
            user_id: ID пользователя в Remnawave.

        Returns:
            Список устройств; пустой, если ни одно не регистрировалось.

        Raises:
            RemnawaveNotFound: Пользователь не найден в панели.
            RemnawaveUnavailable: Панель недоступна.
        """
        data = await self._request("GET", f"/api/hwid/devices/{user_id}")
        return [RemnawaveDevice.model_validate(d) for d in data.get("devices") or []]

    async def delete_device(self, user_id: int, hwid: str) -> None:
        """Удаляет одно устройство пользователя, освобождая место в лимите.

        Args:
            user_id: ID пользователя в Remnawave.
            hwid: HWID удаляемого устройства.

        Raises:
            RemnawaveNotFound: Пользователь или устройство не найдены в панели.
            RemnawaveUnavailable: Панель недоступна.
        """
        await self._request(
            "POST", "/api/hwid/devices/delete", json={"userId": user_id, "hwid": hwid}
        )

    async def delete_all_devices(self, user_id: int) -> None:
        """Удаляет все зарегистрированные устройства пользователя.

        После этого он может заново подключить устройства в пределах лимита.
        Подписка и срок не меняются.

        Args:
            user_id: ID пользователя в Remnawave.

        Raises:
            RemnawaveNotFound: Пользователь не найден в панели.
            RemnawaveUnavailable: Панель недоступна.
        """
        await self._request("POST", "/api/hwid/devices/delete-all", json={"userId": user_id})

    async def extend(self, user_id: int, days: int) -> RemnawaveUser:
        """Продлевает подписку пользователя в Remnawave на указанное число дней.

        Отсчёт идёт от текущей даты окончания, а не от сегодня.

        Args:
            user_id: ID пользователя в Remnawave.
            days: На сколько дней продлить.

        Returns:
            Обновлённый пользователь из панели.

        Raises:
            RemnawaveNotFound: Пользователь не найден в панели.
            RemnawaveUnavailable: Панель недоступна.
        """
        data = await self._request(
            "POST",
            f"/api/users/{user_id}/actions/extend",
            json={"days": days},
        )

        return RemnawaveUser.model_validate(data)

    async def update_expire_at(self, user_id: int, expire_at: datetime) -> RemnawaveUser:
        """Устанавливает точную дату окончания подписки пользователя.

        В отличие от `extend`, задаёт абсолютное значение, а не прибавку, —
        подходит для возобновления истёкшей подписки от «сейчас».

        Args:
            user_id: ID пользователя в Remnawave.
            expire_at: Новая дата окончания; должна быть timezone-aware.

        Returns:
            Обновлённый пользователь из панели.

        Raises:
            RemnawaveNotFound: Пользователь не найден в панели.
            RemnawaveUnavailable: Панель недоступна.
        """
        expire_at_str = expire_at.astimezone(UTC).isoformat().replace("+00:00", "Z")

        data = await self._request(
            "PATCH",
            "/api/users",
            json={
                "id": user_id,
                "expireAt": expire_at_str,
            },
        )

        return RemnawaveUser.model_validate(data)

    async def set_device_limit(self, user_id: int, limit: int) -> RemnawaveUser:
        """Выставляет личный лимит устройств (HWID) пользователя.

        Нужен для существующих пользователей, созданных до появления лимита.

        Args:
            user_id: ID пользователя в Remnawave.
            limit: Сколько устройств разрешено.

        Returns:
            Обновлённый пользователь из панели.

        Raises:
            RemnawaveNotFound: Пользователь не найден в панели.
            RemnawaveUnavailable: Панель недоступна.
        """
        data = await self._request(
            "PATCH", "/api/users", json={"id": user_id, "hwidDeviceLimit": limit}
        )

        return RemnawaveUser.model_validate(data)

    async def list_users(self, start: int = 0, size: int = 100) -> tuple[list[RemnawaveUser], int]:
        """Возвращает страницу пользователей панели и общее их число.

        Args:
            start: Сколько пользователей пропустить (смещение).
            size: Размер страницы (панель принимает от 1 до 1000).

        Returns:
            Пара: пользователи страницы и общее число пользователей в панели.

        Raises:
            RemnawaveUnavailable: Панель недоступна.
        """
        data = await self._request("GET", f"/api/users?start={start}&size={size}")
        users = [RemnawaveUser.model_validate(item) for item in data["users"]]

        return users, int(data["total"])

    async def enable(self, user_id: int) -> None:
        """Включает пользователя в панели, возвращая ему доступ к VPN.

        Args:
            user_id: ID пользователя в Remnawave.

        Raises:
            RemnawaveNotFound: Пользователь не найден в панели.
            RemnawaveUnavailable: Панель недоступна.
        """
        await self._request(
            "POST",
            f"/api/users/{user_id}/actions/enable",
        )

    async def disable(self, user_id: int) -> None:
        """Отключает пользователя в панели, не удаляя его и срок подписки.

        Args:
            user_id: ID пользователя в Remnawave.

        Raises:
            RemnawaveNotFound: Пользователь не найден в панели.
            RemnawaveUnavailable: Панель недоступна.
        """
        await self._request(
            "POST",
            f"/api/users/{user_id}/actions/disable",
        )
