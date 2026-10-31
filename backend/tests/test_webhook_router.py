"""Тесты эндпоинта вебхука: ранний ответ 200 на событие без изменений и 404 на чужую платёжку."""

import hashlib
import hmac
import json
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from fastapi.testclient import TestClient

from app.api import deps
from app.core.config import settings
from app.integrations.payments.rollypay import RollyPayProvider
from app.main import app

SECRET = "whsec_router"


@pytest.fixture
def service():
    """Сервис-заглушка: если роутер всё-таки обратится к нему, тест это заметит."""
    stub = SimpleNamespace(handle_event=AsyncMock(return_value=None))
    app.dependency_overrides[deps.get_webhook_payment_service] = lambda: stub
    app.dependency_overrides[deps.get_telegram_client] = lambda: SimpleNamespace()
    yield stub
    app.dependency_overrides.clear()


@pytest.fixture
def rollypay(monkeypatch):
    monkeypatch.setattr(settings, "rollypay_api_key", "key")
    monkeypatch.setattr(settings, "rollypay_signing_secret", SECRET)
    monkeypatch.setattr(settings, "rollypay_test", False)


def post(payload: dict, provider: str = "rollypay", signature: str | None = None):
    body = json.dumps(payload).encode()
    ts = "1790000000"
    sig = (
        signature
        or hmac.new(SECRET.encode(), ts.encode() + b"." + body, hashlib.sha256).hexdigest()
    )
    client = TestClient(app)  # без `with`: lifespan (панель, Telegram) не запускается
    return client.post(
        f"/api/v1/payments/webhook/{provider}",
        content=body,
        headers={"X-Signature": sig, "X-Timestamp": ts, "Content-Type": "application/json"},
    )


def test_created_event_gets_200_without_touching_the_service(service, rollypay):
    resp = post({"event_type": "payment.created", "payment_id": "p", "test": False})

    assert resp.status_code == 200
    assert resp.json() == {"ok": True}
    service.handle_event.assert_not_awaited()


def test_test_event_in_production_gets_200_without_touching_the_service(service, rollypay):
    resp = post({"event_type": "payment.paid", "payment_id": "p", "amount": "120.00", "test": True})

    assert resp.status_code == 200
    service.handle_event.assert_not_awaited()


def test_paid_event_reaches_the_service(service, rollypay):
    resp = post(
        {"event_type": "payment.paid", "payment_id": "p", "amount": "120.00", "test": False}
    )

    assert resp.status_code == 200
    service.handle_event.assert_awaited_once()
    event = service.handle_event.await_args.args[0]
    assert (event.provider_payment_id, event.amount_kopecks) == ("p", 12_000)


def test_bad_signature_is_400(service, rollypay):
    resp = post({"event_type": "payment.paid", "payment_id": "p"}, signature="0" * 64)

    assert resp.status_code == 400
    service.handle_event.assert_not_awaited()


def test_unknown_provider_is_404(service):
    assert post({"x": 1}, provider="nope").status_code == 404


def test_unconfigured_rollypay_is_404(service, monkeypatch):
    """Без ключей RollyPay не подключён: вебхук не должен проверяться пустым секретом."""
    monkeypatch.setattr(settings, "rollypay_signing_secret", "")

    assert post({"event_type": "payment.paid", "payment_id": "p"}).status_code == 404


def test_build_provider_rollypay(rollypay):
    provider = deps.build_provider("rollypay")

    assert isinstance(provider, RollyPayProvider)
    assert provider.test is False
    assert provider.name == "rollypay"
