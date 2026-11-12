"""Бонус за подписку на канал: выдача один раз, блокировка строки, 409 на повтор, /stats."""

import json
from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock

import httpx
import pytest
from fastapi.testclient import TestClient

from app.api import deps
from app.core.config import settings
from app.core.exceptions import ChannelBonusAlreadyGranted
from app.integrations.remnawave.schemas import RemnawaveUser
from app.integrations.telegram.client import TelegramClient
from app.main import app
from app.models import User
from app.services.subscription import SubscriptionInfo, SubscriptionService

NOW = datetime.now(UTC)
HEADERS = {"X-Service-Token": settings.internal_api_token}


def rw_user(days: int = 10) -> RemnawaveUser:
    return RemnawaveUser(
        id=42,
        short_uuid="abc",
        username="user_7",
        status="ACTIVE",
        expire_at=NOW + timedelta(days=days),
        subscription_url="https://sub.example/x",
    )


def make_service(user: User) -> tuple[SubscriptionService, AsyncMock]:
    service = SubscriptionService(AsyncMock(), AsyncMock(), settings)
    service.users = AsyncMock()
    service.users.lock.return_value = user
    service.grant_access = AsyncMock(return_value=rw_user(15))
    return service, service.users


# --- сервис ---


async def test_bonus_grants_days_and_marks_user():
    user = User(id=7, telegram_id=555, remnawave_id=42)
    service, users = make_service(user)

    result = await service.grant_channel_bonus(user)

    users.lock.assert_awaited_once_with(user)
    service.grant_access.assert_awaited_once_with(user=user, days=settings.channel_bonus_days)
    users.mark_channel_bonus.assert_awaited_once()
    assert users.mark_channel_bonus.await_args.args[0] is user
    service.session.commit.assert_awaited_once()
    assert result.expire_at == rw_user(15).expire_at


async def test_bonus_without_subscription_creates_it():
    user = User(id=7, telegram_id=555, remnawave_id=None)
    service, _ = make_service(user)

    await service.grant_channel_bonus(user)

    service.grant_access.assert_awaited_once_with(user=user, days=settings.channel_bonus_days)


async def test_bonus_second_time_is_rejected_and_nothing_granted():
    user = User(id=7, telegram_id=555, remnawave_id=42, channel_bonus_at=NOW)
    service, users = make_service(user)

    with pytest.raises(ChannelBonusAlreadyGranted):
        await service.grant_channel_bonus(user)

    service.grant_access.assert_not_awaited()
    users.mark_channel_bonus.assert_not_awaited()
    service.session.commit.assert_not_awaited()


async def test_double_click_sees_flag_after_lock():
    """Второй запрос пришёл с устаревшим объектом (флага нет), но после блокировки строки
    перечитанная запись уже помечена: бонус не выдаётся повторно."""
    stale = User(id=7, telegram_id=555, remnawave_id=42, channel_bonus_at=None)
    fresh = User(id=7, telegram_id=555, remnawave_id=42, channel_bonus_at=NOW)
    service, users = make_service(stale)
    users.lock.return_value = fresh

    with pytest.raises(ChannelBonusAlreadyGranted):
        await service.grant_channel_bonus(stale)

    service.grant_access.assert_not_awaited()


async def test_panel_failure_leaves_user_unmarked():
    user = User(id=7, telegram_id=555, remnawave_id=42)
    service, users = make_service(user)
    service.grant_access.side_effect = RuntimeError("panel down")

    with pytest.raises(RuntimeError):
        await service.grant_channel_bonus(user)

    users.mark_channel_bonus.assert_not_awaited()
    service.session.commit.assert_not_awaited()


# --- API ---


@pytest.fixture
def client():
    with TestClient(app) as c:
        yield c
    app.dependency_overrides.clear()


def info() -> SubscriptionInfo:
    return SubscriptionInfo(
        status="ACTIVE",
        expire_at=NOW + timedelta(days=15),
        subscription_url="https://sub.example/x",
        devices_used=1,
        device_limit=3,
        days_left=15,
        plan_title="Пробный период",
    )


def test_api_grants_bonus(client):
    user = User(id=7, telegram_id=555, remnawave_id=42)
    service = AsyncMock()
    service.grant_channel_bonus.return_value = rw_user(15)
    service.describe.return_value = info()
    app.dependency_overrides[deps.get_telegram_user] = lambda: user
    app.dependency_overrides[deps.get_subscription_service] = lambda: service

    resp = client.post("/api/v1/internal/telegram/555/channel-bonus", headers=HEADERS)

    assert resp.status_code == 201
    assert resp.json()["days_left"] == 15
    service.grant_channel_bonus.assert_awaited_once_with(user)


def test_api_repeat_is_409(client):
    service = AsyncMock()
    service.grant_channel_bonus.side_effect = ChannelBonusAlreadyGranted()
    app.dependency_overrides[deps.get_telegram_user] = lambda: User(id=7, telegram_id=555)
    app.dependency_overrides[deps.get_subscription_service] = lambda: service

    resp = client.post("/api/v1/internal/telegram/555/channel-bonus", headers=HEADERS)

    assert resp.status_code == 409


def test_api_requires_service_token(client):
    resp = client.post("/api/v1/internal/telegram/555/channel-bonus")
    assert resp.status_code in (401, 403)


def test_users_endpoint_reports_bonus_flag(client):
    auth = AsyncMock()
    auth.get_or_create_by_telegram.return_value = User(
        id=7, telegram_id=555, channel_bonus_at=NOW, trial_used_at=None
    )
    app.dependency_overrides[deps.get_auth_service] = lambda: auth

    resp = client.post(
        "/api/v1/internal/telegram/users", json={"telegram_id": 555}, headers=HEADERS
    )

    assert resp.status_code == 200
    assert resp.json()["channel_bonus_available"] is False
    assert resp.json()["trial_available"] is True


def test_stats_endpoint(client):
    repo = AsyncMock()
    repo.count_stats.return_value = {
        "users": 9,
        "bot_users": 6,
        "app_users": 3,
        "trials": 5,
        "channel_bonuses": 2,
        "with_panel_account": 8,
    }
    app.dependency_overrides[deps.get_user_repository] = lambda: repo

    resp = client.get("/api/v1/internal/telegram/stats", headers=HEADERS)

    assert resp.status_code == 200
    assert resp.json()["channel_bonuses"] == 2 and resp.json()["users"] == 9


# --- Telegram: sendPhoto ---


async def test_send_photo_is_multipart_with_markup():
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(200, json={"ok": True})

    http = httpx.AsyncClient(
        base_url="https://api.invalid/bot123/", transport=httpx.MockTransport(handler)
    )
    await TelegramClient(http).send_photo(
        555, b"png", "<b>Готово</b>", {"inline_keyboard": [[{"text": "x", "callback_data": "y"}]]}
    )

    req = seen[0]
    assert req.url.path.endswith("/sendPhoto")
    assert req.headers["content-type"].startswith("multipart/form-data")
    body = req.content.decode("utf-8", "ignore")
    assert 'name="chat_id"' in body and "555" in body
    assert 'name="photo"' in body and "png" in body
    assert (
        json.dumps({"inline_keyboard": [[{"text": "x", "callback_data": "y"}]]}, ensure_ascii=False)
        in body
    )
