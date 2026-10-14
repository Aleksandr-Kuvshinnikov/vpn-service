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
from app.integrations.remnawave.schemas import RemnawaveUser


def create_remnawave_http(settings: Settings) -> httpx.AsyncClient:
    return httpx.AsyncClient(
        base_url=settings.remnawave_base_url,
        headers={"Authorization": f"Bearer {settings.remnawave_api_token}"},
        timeout=settings.remnawave_timeout,
    )


class RemnawaveClient:
    def __init__(self, http: httpx.AsyncClient) -> None:
        self._http = http

    async def _request(self, method: str, path: str, json: dict | None = None) -> dict:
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
        data = await self._request("GET", f"/api/users/{user_id}")
        return RemnawaveUser.model_validate(data)

    async def get_user_by_username(self, username: str) -> RemnawaveUser:

        user_data = await self._request("GET", f"/api/users/by-username/{username}")
        return RemnawaveUser.model_validate(user_data)

    async def create_user(
        self, username: str, expire_at: datetime, squad_uuids: list[str]
    ) -> RemnawaveUser:

        expire_at_str = expire_at.astimezone(UTC).isoformat().replace("+00:00", "Z")
        new_user = await self._request(
            "POST",
            "/api/users",
            json={
                "username": username,
                "expireAt": expire_at_str,
                "activeInternalSquads": squad_uuids,
            },
        )

        return RemnawaveUser.model_validate(new_user)

    async def extend(self, user_id: int, days: int) -> RemnawaveUser:

        data = await self._request(
            "POST",
            f"/api/users/{user_id}/actions/extend",
            json={"days": days},
        )

        return RemnawaveUser.model_validate(data)

    async def update_expire_at(self, user_id: int, expire_at: datetime) -> RemnawaveUser:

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

    async def enable(self, user_id: int) -> None:
        await self._request(
            "POST",
            f"/api/users/{user_id}/actions/enable",
        )

    async def disable(self, user_id: int) -> None:

        await self._request(
            "POST",
            f"/api/users/{user_id}/actions/disable",
        )
