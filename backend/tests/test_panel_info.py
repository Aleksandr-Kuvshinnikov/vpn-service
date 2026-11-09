"""Тесты записи Telegram ID и заметки в панель: клиент Remnawave и SubscriptionService."""

import json
from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock

import httpx
import pytest

from app.core.config import settings
from app.integrations.remnawave.client import RemnawaveClient
from app.integrations.remnawave.exceptions import RemnawaveUnavailable
from app.integrations.remnawave.schemas import RemnawaveUser
from app.models import User
from app.services.subscription import SubscriptionService

NOW = datetime.now(UTC)


def rw_user(expire_in_days: int = 10) -> RemnawaveUser:
    return RemnawaveUser(
        id=42,
        short_uuid="abc",
        username="user_1",
        status="ACTIVE",
        expire_at=NOW + timedelta(days=expire_in_days),
        subscription_url="https://sub.invalid/abc",
    )


def panel_response(body: dict) -> dict:
    return {
        "response": {
            "id": 42,
            "shortUuid": "abc",
            "username": "user_1",
            "status": "ACTIVE",
            "expireAt": "2026-12-01T00:00:00.000Z",
            "subscriptionUrl": "https://sub.invalid/abc",
            **body,
        }
    }


def make_client(seen: list[httpx.Request]) -> RemnawaveClient:
    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(200, json=panel_response({}))

    http = httpx.AsyncClient(
        base_url="https://panel.invalid", transport=httpx.MockTransport(handler)
    )
    return RemnawaveClient(http)


async def test_create_user_sends_telegram_id_and_description():
    seen: list[httpx.Request] = []
    await make_client(seen).create_user(
        "user_1", NOW, ["squad"], device_limit=3, telegram_id=555, description="@alice | id 1"
    )

    body = json.loads(seen[0].content)
    assert body["telegramId"] == 555
    assert body["description"] == "@alice | id 1"
    assert body["hwidDeviceLimit"] == 3


async def test_create_user_omits_optional_fields():
    seen: list[httpx.Request] = []
    await make_client(seen).create_user("user_1", NOW, ["squad"])

    body = json.loads(seen[0].content)
    assert "telegramId" not in body
    assert "description" not in body


async def test_update_info_is_a_patch_with_id():
    seen: list[httpx.Request] = []
    await make_client(seen).update_info(42, 555, "@alice | id 1")

    request = seen[0]
    assert (request.method, request.url.path) == ("PATCH", "/api/users")
    assert json.loads(request.content) == {
        "id": 42,
        "telegramId": 555,
        "description": "@alice | id 1",
    }


async def test_update_info_skips_none_fields():
    seen: list[httpx.Request] = []
    await make_client(seen).update_info(42, None, "id 1")

    assert json.loads(seen[0].content) == {"id": 42, "description": "id 1"}


@pytest.mark.parametrize(("username", "expected"), [("alice", "@alice | id 7"), (None, "id 7")])
def test_panel_description(username, expected):
    user = User(id=7, telegram_id=555, telegram_username=username)

    assert SubscriptionService._panel_description(user) == expected


def make_service(rw: AsyncMock) -> SubscriptionService:
    service = SubscriptionService(AsyncMock(), rw, settings)
    service.users = AsyncMock()
    return service


async def test_new_panel_user_gets_telegram_id_and_description():
    rw = AsyncMock()
    rw.create_user.return_value = rw_user()
    service = make_service(rw)
    user = User(id=7, telegram_id=555, telegram_username="alice", remnawave_id=None)

    await service.grant_access(user, 30)

    kwargs = rw.create_user.await_args.kwargs
    assert kwargs["telegram_id"] == 555
    assert kwargs["description"] == "@alice | id 7"
    rw.update_info.assert_not_awaited()


async def test_existing_panel_user_is_updated_before_extension():
    order: list[str] = []
    rw = AsyncMock()
    rw.get_user.return_value = rw_user(expire_in_days=10)
    rw.update_info.side_effect = lambda *a, **k: order.append("update_info")
    rw.extend.side_effect = lambda *a, **k: order.append("extend")
    service = make_service(rw)
    user = User(id=7, telegram_id=555, telegram_username="alice", remnawave_id=42)

    await service.grant_access(user, 30)

    rw.update_info.assert_awaited_once_with(42, 555, "@alice | id 7", tag="BOT", email=None)
    assert order == ["update_info", "extend"]


async def test_expired_panel_user_is_updated_too():
    rw = AsyncMock()
    rw.get_user.return_value = rw_user(expire_in_days=-5)
    service = make_service(rw)
    user = User(id=7, telegram_id=555, telegram_username=None, remnawave_id=42)

    await service.grant_access(user, 30)

    rw.update_info.assert_awaited_once_with(42, 555, "id 7", tag="BOT", email=None)
    rw.update_expire_at.assert_awaited_once()


async def test_update_info_failure_does_not_block_the_extension(caplog):
    rw = AsyncMock()
    rw.get_user.return_value = rw_user(expire_in_days=10)
    rw.update_info.side_effect = RemnawaveUnavailable("panel is down")
    service = make_service(rw)
    user = User(id=7, telegram_id=555, telegram_username="alice", remnawave_id=42)

    with caplog.at_level("WARNING"):
        await service.grant_access(user, 30)

    rw.extend.assert_awaited_once_with(42, 30)
    assert "Panel info update for user 7 failed" in caplog.text


async def test_web_user_without_telegram_id():
    rw = AsyncMock()
    rw.create_user.return_value = rw_user()
    service = make_service(rw)
    user = User(id=8, telegram_id=None, telegram_username=None, remnawave_id=None)

    await service.grant_access(user, 30)

    kwargs = rw.create_user.await_args.kwargs
    assert kwargs["telegram_id"] is None
    assert kwargs["description"] == "id 8"


def test_remnawave_user_reads_new_fields():
    parsed = RemnawaveUser.model_validate(
        panel_response({"telegramId": 555, "description": "x"})["response"]
    )

    assert (parsed.telegram_id, parsed.description) == (555, "x")


async def test_email_is_sent_only_when_given():
    seen: list[httpx.Request] = []
    client = make_client(seen)
    await client.create_user("user_1", NOW, ["squad"], email="a@b.co")
    await client.update_info(42, None, "a@b.co | id 1", email="a@b.co")
    await client.update_info(42, None, "id 1")

    assert json.loads(seen[0].content)["email"] == "a@b.co"
    assert json.loads(seen[1].content) == {
        "id": 42,
        "description": "a@b.co | id 1",
        "email": "a@b.co",
    }
    assert "email" not in json.loads(seen[2].content)
