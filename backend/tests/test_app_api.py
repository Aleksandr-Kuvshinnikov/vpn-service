"""Тесты публичного API приложения: вход, профиль, подписка, тарифы и оплата по каналу app."""

from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from fastapi.testclient import TestClient

from app.api import deps
from app.core.config import settings
from app.core.exceptions import (
    EmailDeliveryUnavailable,
    InvalidCode,
    InvalidToken,
    RateLimited,
    SubscriptionNotFound,
)
from app.core.plans import Channel
from app.main import app
from app.models import User
from app.services.auth import TokenPair
from app.services.subscription import SubscriptionInfo

USER = User(id=7, email="alex@example.com", is_active=True, trial_used_at=None)


@pytest.fixture
def client():
    yield TestClient(app)
    app.dependency_overrides.clear()


def info(status="ACTIVE", days_left=10) -> SubscriptionInfo:
    return SubscriptionInfo(
        status=status,
        expire_at=datetime.now(UTC) + timedelta(days=days_left),
        subscription_url="https://sub.example.com/api/sub/tok",
        devices_used=1,
        device_limit=3,
        days_left=days_left,
        plan_title="1 месяц",
    )


def as_user(user: User = USER) -> None:
    app.dependency_overrides[deps.get_current_user] = lambda: user


def override(dep, value) -> AsyncMock:
    mock = value if isinstance(value, AsyncMock) else AsyncMock()
    app.dependency_overrides[dep] = lambda: mock
    return mock


# --- вход по почте ---


def test_request_code_ok(client):
    service = override(deps.get_email_auth_service, AsyncMock())

    resp = client.post(
        "/api/v1/auth/email/request-code",
        json={"email": "alex@example.com"},
        headers={"X-Client": "climb-app/0.1"},
    )

    assert resp.status_code == 200
    assert resp.json() == {"ok": True}
    service.request_code.assert_awaited_once()
    assert service.request_code.await_args.args[0] == "alex@example.com"


def test_request_code_rejects_bad_email(client):
    override(deps.get_email_auth_service, AsyncMock())

    resp = client.post("/api/v1/auth/email/request-code", json={"email": "not-an-email"})

    assert resp.status_code == 422


def test_rate_limit_gives_429_with_retry_after(client):
    service = override(deps.get_email_auth_service, AsyncMock())
    service.request_code.side_effect = RateLimited(42)

    resp = client.post("/api/v1/auth/email/request-code", json={"email": "alex@example.com"})

    assert resp.status_code == 429
    assert resp.headers["Retry-After"] == "42"
    assert resp.json()["retry_after"] == 42


def test_email_not_configured_gives_503(client):
    service = override(deps.get_email_auth_service, AsyncMock())
    service.request_code.side_effect = EmailDeliveryUnavailable()

    resp = client.post("/api/v1/auth/email/request-code", json={"email": "alex@example.com"})

    assert resp.status_code == 503


def test_verify_code_returns_tokens_in_body_without_cookie(client):
    service = override(deps.get_email_auth_service, AsyncMock())
    service.verify_code.return_value = TokenPair(access_token="a", refresh_token="r")

    resp = client.post(
        "/api/v1/auth/email/verify-code", json={"email": "alex@example.com", "code": "123456"}
    )

    assert resp.status_code == 200
    body = resp.json()
    assert body["access_token"] == "a"
    assert body["refresh_token"] == "r"
    assert body["token_type"] == "bearer"
    assert body["expires_in"] == settings.access_token_ttl_minutes * 60
    assert "set-cookie" not in resp.headers


def test_verify_code_wrong_gives_400(client):
    service = override(deps.get_email_auth_service, AsyncMock())
    service.verify_code.side_effect = InvalidCode()

    resp = client.post(
        "/api/v1/auth/email/verify-code", json={"email": "alex@example.com", "code": "123456"}
    )

    assert resp.status_code == 400
    assert resp.json() == {"detail": "Invalid or expired code"}


@pytest.mark.parametrize("code", ["12345", "1234567", "abcdef", "12 456", ""])
def test_verify_code_validates_format(client, code):
    override(deps.get_email_auth_service, AsyncMock())

    resp = client.post(
        "/api/v1/auth/email/verify-code", json={"email": "alex@example.com", "code": code}
    )

    assert resp.status_code == 422


def test_refresh_takes_token_from_body(client):
    service = override(deps.get_email_auth_service, AsyncMock())
    service.refresh.return_value = TokenPair(access_token="a2", refresh_token="r2")

    resp = client.post("/api/v1/auth/refresh", json={"refresh_token": "r1"})

    assert resp.status_code == 200
    assert resp.json()["refresh_token"] == "r2"
    service.refresh.assert_awaited_once_with("r1")


def test_refresh_with_bad_token_gives_401(client):
    service = override(deps.get_email_auth_service, AsyncMock())
    service.refresh.side_effect = InvalidToken()

    resp = client.post("/api/v1/auth/refresh", json={"refresh_token": "bad"})

    assert resp.status_code == 401


def test_logout_is_204(client):
    service = override(deps.get_email_auth_service, AsyncMock())

    resp = client.post("/api/v1/auth/logout", json={"refresh_token": "r1"})

    assert resp.status_code == 204
    service.logout.assert_awaited_once_with("r1")


@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("post", "/api/v1/auth/register"),
        ("post", "/api/v1/auth/login"),
        ("get", "/api/v1/users/me"),
        ("get", "/api/v1/subscriptions"),
    ],
)
def test_old_endpoints_are_gone(client, method, path):
    assert getattr(client, method)(path).status_code == 404


# --- профиль и подписка ---


def test_me_requires_token(client):
    assert client.get("/api/v1/me").status_code == 401


def test_me(client):
    as_user()

    resp = client.get("/api/v1/me")

    assert resp.json() == {"id": 7, "email": "alex@example.com", "trial_available": True}


def test_subscription_active(client):
    as_user()
    service = override(deps.get_subscription_service, AsyncMock())
    service.get_subscription_info.return_value = info()

    body = client.get("/api/v1/me/subscription").json()

    assert body["active"] is True
    assert body["subscription_url"] == "https://sub.example.com/api/sub/tok"
    assert body["devices_used"] == 1
    assert body["device_limit"] == 3


def test_subscription_expired_is_not_active(client):
    as_user()
    service = override(deps.get_subscription_service, AsyncMock())
    service.get_subscription_info.return_value = info(status="EXPIRED", days_left=0)

    assert client.get("/api/v1/me/subscription").json()["active"] is False


def test_subscription_missing_is_200_inactive(client):
    as_user()
    service = override(deps.get_subscription_service, AsyncMock())
    service.get_subscription_info.side_effect = SubscriptionNotFound()

    resp = client.get("/api/v1/me/subscription")

    assert resp.status_code == 200
    assert resp.json()["active"] is False
    assert resp.json()["subscription_url"] is None


def test_trial_returns_subscription(client):
    as_user()
    service = override(deps.get_subscription_service, AsyncMock())
    service.describe.return_value = info()

    resp = client.post("/api/v1/me/trial")

    assert resp.status_code == 201
    assert resp.json()["active"] is True
    service.start_trial.assert_awaited_once_with(USER)


def test_devices_reset(client):
    as_user()
    service = override(deps.get_subscription_service, AsyncMock())

    resp = client.post("/api/v1/me/devices/reset")

    assert resp.status_code == 204
    service.reset_devices.assert_awaited_once_with(USER)


# --- тарифы и оплата ---


def test_plans_have_app_prices(client, monkeypatch):
    monkeypatch.setattr(settings, "payments_enabled", True)
    monkeypatch.setattr(settings, "app_payments_only_for", "")

    body = client.get("/api/v1/plans").json()

    assert {p["code"]: p["price_rub"] for p in body["plans"]} == {
        "1m": 220,
        "3m": 590,
        "6m": 1090,
        "12m": 1990,
    }
    assert body["payments_enabled"] is True


def test_plans_for_guest_hide_payments_when_restricted(client, monkeypatch):
    monkeypatch.setattr(settings, "payments_enabled", True)
    monkeypatch.setattr(settings, "app_payments_only_for", "alex@example.com")

    assert client.get("/api/v1/plans").json()["payments_enabled"] is False

    app.dependency_overrides[deps.get_optional_user] = lambda: USER
    assert client.get("/api/v1/plans").json()["payments_enabled"] is True


def test_plans_with_bad_token_is_401(client):
    resp = client.get("/api/v1/plans", headers={"Authorization": "Bearer garbage"})

    assert resp.status_code == 401


def test_bot_plans_keep_bot_prices(client):
    resp = client.get(
        "/api/v1/internal/telegram/plans", headers={"X-Service-Token": "test-internal"}
    )

    assert {p["code"]: p["price_rub"] for p in resp.json()["plans"]}["1m"] == 120


def test_payment_uses_app_channel_and_returns_pay_url(client, monkeypatch):
    monkeypatch.setattr(settings, "payments_enabled", True)
    monkeypatch.setattr(settings, "app_payments_only_for", "")
    as_user()
    service = override(deps.get_payment_service, AsyncMock())
    service.create_payment.return_value = "https://pay.example/tok"

    resp = client.post("/api/v1/me/payments", json={"plan": "1m"})

    assert resp.status_code == 201
    assert resp.json() == {"pay_url": "https://pay.example/tok"}
    kwargs = service.create_payment.await_args.kwargs
    assert kwargs["channel"] == Channel.APP
    assert kwargs["plan"] == "1m"


def test_client_cannot_choose_channel_or_price(client, monkeypatch):
    monkeypatch.setattr(settings, "payments_enabled", True)
    monkeypatch.setattr(settings, "app_payments_only_for", "")
    as_user()
    service = override(deps.get_payment_service, AsyncMock())
    service.create_payment.return_value = "https://pay.example/tok"

    client.post("/api/v1/me/payments", json={"plan": "1m", "channel": "bot", "price": 1})

    assert service.create_payment.await_args.kwargs["channel"] == Channel.APP


def test_payment_disabled_gives_503(client, monkeypatch):
    monkeypatch.setattr(settings, "payments_enabled", False)
    as_user()
    service = override(deps.get_payment_service, AsyncMock())

    resp = client.post("/api/v1/me/payments", json={"plan": "1m"})

    assert resp.status_code == 503
    service.create_payment.assert_not_awaited()


def test_payment_only_for_filters_by_email(client, monkeypatch):
    monkeypatch.setattr(settings, "payments_enabled", True)
    monkeypatch.setattr(settings, "app_payments_only_for", "tester@example.com")
    as_user()
    service = override(deps.get_payment_service, AsyncMock())

    assert client.post("/api/v1/me/payments", json={"plan": "1m"}).status_code == 503

    as_user(SimpleNamespace(id=9, email="Tester@Example.com", is_active=True))
    service.create_payment.return_value = "https://pay.example/ok"
    assert client.post("/api/v1/me/payments", json={"plan": "1m"}).status_code == 201


def test_payment_rejects_unknown_plan(client, monkeypatch):
    monkeypatch.setattr(settings, "payments_enabled", True)
    monkeypatch.setattr(settings, "app_payments_only_for", "")
    as_user()
    override(deps.get_payment_service, AsyncMock())

    assert client.post("/api/v1/me/payments", json={"plan": "99m"}).status_code == 422


# --- версия приложения ---


def test_app_version_from_release_file(client, tmp_path, monkeypatch):
    release = tmp_path / "app_release.json"
    release.write_text(
        '{"latest": "0.2.0", "min_supported": "0.1.0", "url": "https://x/download"}',
        encoding="utf-8",
    )
    monkeypatch.setattr("app.api.v1.app_version.settings.app_release_file", str(release))
    resp = client.get("/api/v1/app/version")
    assert resp.status_code == 200
    assert resp.json() == {
        "latest": "0.2.0",
        "min_supported": "0.1.0",
        "url": "https://x/download",
        "notes": "",
        "installer_url": None,
        "sha256": None,
        "size": None,
    }


def test_app_version_503_when_file_missing_or_broken(client, tmp_path, monkeypatch):
    missing = tmp_path / "nope.json"
    monkeypatch.setattr("app.api.v1.app_version.settings.app_release_file", str(missing))
    assert client.get("/api/v1/app/version").status_code == 503
    broken = tmp_path / "app_release.json"
    broken.write_text('{"latest": "1"}', encoding="utf-8")
    monkeypatch.setattr("app.api.v1.app_version.settings.app_release_file", str(broken))
    assert client.get("/api/v1/app/version").status_code == 503
