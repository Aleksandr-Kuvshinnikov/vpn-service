"""Способ оплаты (СБП или картой), почта и IP плательщика: от запроса до платёжки."""

from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from fastapi.testclient import TestClient

from app.api import deps
from app.core.config import settings
from app.core.plans import Channel, Plan
from app.integrations.payments.base import CreatedPayment, PaymentMethod
from app.main import app
from app.models import User
from app.models.payment import Payment
from app.services.payment import PaymentService

BOT_HEADERS = {"X-Service-Token": "test-internal"}


class RecordingProvider:
    name = "freekassa"

    def __init__(self) -> None:
        self.payer = None

    async def create_payment(self, payment, description, return_urls=None, payer=None):
        self.payer = payer
        return CreatedPayment("1", "https://pay.example/x")


class FakePayments:
    async def create(self, user_id, plan, amount_kopecks, provider, channel="bot"):
        return Payment(id=1, user_id=user_id, plan=plan, amount_kopecks=amount_kopecks)

    async def set_provider_payment_id(self, payment, provider_payment_id):
        payment.provider_payment_id = provider_payment_id


def make_service() -> tuple[PaymentService, RecordingProvider]:
    provider = RecordingProvider()
    service = PaymentService(AsyncMock(), provider, AsyncMock())
    service.payments = FakePayments()
    return service, provider


# --- что уходит платёжке ---


async def test_bot_payer_is_telegram_mail_and_bot_server_ip():
    service, provider = make_service()
    user = User(id=1, telegram_id=555, email=None)

    await service.create_payment(user, Plan.M1, Channel.BOT, PaymentMethod.CARD)

    assert provider.payer.email == "555@telegram.org"
    assert provider.payer.ip == settings.freekassa_bot_ip == "94.228.166.215"
    assert provider.payer.method == PaymentMethod.CARD


async def test_app_payer_is_real_mail_and_real_ip():
    service, provider = make_service()
    user = User(id=1, telegram_id=None, email="alex@example.com")

    await service.create_payment(
        user, Plan.M1, Channel.APP, PaymentMethod.SBP, client_ip="194.106.194.83"
    )

    assert provider.payer.email == "alex@example.com"
    assert provider.payer.ip == "194.106.194.83"
    assert provider.payer.method == PaymentMethod.SBP


async def test_bot_ignores_a_client_ip():
    service, provider = make_service()

    await service.create_payment(
        User(id=1, telegram_id=555), Plan.M1, Channel.BOT, client_ip="1.2.3.4"
    )

    assert provider.payer.ip == "94.228.166.215"


# --- запросы API ---


@pytest.fixture
def client():
    yield TestClient(app)
    app.dependency_overrides.clear()


def test_app_passes_method_and_the_real_client_ip(client, monkeypatch):
    monkeypatch.setattr(settings, "payments_enabled", True)
    monkeypatch.setattr(settings, "app_payments_only_for", "")
    app.dependency_overrides[deps.get_current_user] = lambda: SimpleNamespace(
        id=1, email="a@example.com"
    )
    service = AsyncMock()
    service.create_payment.return_value = "https://pay.example/x"
    app.dependency_overrides[deps.get_payment_service] = lambda: service

    resp = client.post("/api/v1/me/payments", json={"plan": "1m", "method": "card"})

    assert resp.status_code == 201
    kwargs = service.create_payment.await_args.kwargs
    assert kwargs["method"] == PaymentMethod.CARD
    assert kwargs["client_ip"] == "testclient"
    assert kwargs["channel"] == Channel.APP


def test_method_is_optional_and_unknown_one_is_rejected(client, monkeypatch):
    monkeypatch.setattr(settings, "payments_enabled", True)
    monkeypatch.setattr(settings, "app_payments_only_for", "")
    app.dependency_overrides[deps.get_current_user] = lambda: SimpleNamespace(
        id=1, email="a@example.com"
    )
    service = AsyncMock()
    service.create_payment.return_value = "https://pay.example/x"
    app.dependency_overrides[deps.get_payment_service] = lambda: service

    ok = client.post("/api/v1/me/payments", json={"plan": "1m"})
    bad = client.post("/api/v1/me/payments", json={"plan": "1m", "method": "bitcoin"})

    assert ok.status_code == 201
    assert service.create_payment.await_args.kwargs["method"] is None
    assert bad.status_code == 422


def test_bot_endpoint_passes_method(client, monkeypatch):
    monkeypatch.setattr(settings, "payments_enabled", True)
    monkeypatch.setattr(settings, "payments_only_for", "")
    service = AsyncMock()
    service.create_payment.return_value = "https://pay.example/x"
    app.dependency_overrides[deps.get_payment_service] = lambda: service
    app.dependency_overrides[deps.get_telegram_user] = lambda tg_id: SimpleNamespace(id=1)

    resp = client.post(
        "/api/v1/internal/telegram/555/payments",
        json={"plan": "1m", "method": "sbp"},
        headers=BOT_HEADERS,
    )

    assert resp.status_code == 201
    assert service.create_payment.await_args.kwargs["method"] == PaymentMethod.SBP


# --- список способов в каталоге ---


@pytest.mark.parametrize(
    ("provider", "expected"),
    [("freekassa", ["sbp", "card"]), ("rollypay", []), ("fake", [])],
)
def test_catalogs_offer_methods_only_for_freekassa(client, monkeypatch, provider, expected):
    monkeypatch.setattr(settings, "payment_provider", provider)
    monkeypatch.setattr(settings, "payments_enabled", True)
    monkeypatch.setattr(settings, "payments_only_for", "")
    monkeypatch.setattr(settings, "app_payments_only_for", "")

    app_catalog = client.get("/api/v1/plans").json()
    bot_catalog = client.get("/api/v1/internal/telegram/plans", headers=BOT_HEADERS).json()

    assert app_catalog["payment_methods"] == expected
    assert bot_catalog["payment_methods"] == expected
