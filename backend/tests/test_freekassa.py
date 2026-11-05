"""Тесты FreeKassa: ссылка на оплату, проверка уведомлений, ответ YES, повторы. Сеть не нужна."""

import hashlib
from datetime import UTC, datetime
from types import SimpleNamespace
from unittest.mock import AsyncMock
from urllib.parse import parse_qs, urlencode, urlsplit

import pytest
from fastapi.testclient import TestClient

from app.api import deps
from app.core.config import settings
from app.integrations.payments.exceptions import InvalidWebhook
from app.integrations.payments.freekassa import DEFAULT_ALLOWED_IPS, FreeKassaProvider
from app.main import app
from app.models import User
from app.models.payment import Payment, PaymentStatus
from app.services.payment import PaymentService

MID = "7012"
S1 = "secret-one"
S2 = "secret-two"
FK_IP = "168.119.157.136"


def md5(text: str) -> str:
    return hashlib.md5(text.encode()).hexdigest()


def provider() -> FreeKassaProvider:
    return FreeKassaProvider(MID, S1, S2)


def payment(amount_kopecks: int = 12_000, pid: int = 154) -> Payment:
    return Payment(
        id=pid,
        user_id=1,
        plan="1m",
        amount_kopecks=amount_kopecks,
        status=PaymentStatus.PENDING,
        provider="freekassa",
        provider_payment_id=str(pid),
    )


def notification(amount: str = "120.00", order: str = "154", secret: str = S2, **extra) -> bytes:
    fields = {
        "MERCHANT_ID": MID,
        "AMOUNT": amount,
        "MERCHANT_ORDER_ID": order,
        "intid": "99",
        "CUR_ID": "36",
        "P_EMAIL": "a@example.com",
        "SIGN": md5(f"{MID}:{amount}:{secret}:{order}"),
    }
    fields.update(extra)
    return urlencode(fields).encode()


# --- создание платежа ---


async def test_create_payment_builds_signed_link():
    created = await provider().create_payment(payment(), "Climb — 1 месяц")

    parts = urlsplit(created.confirmation_url)
    query = {k: v[0] for k, v in parse_qs(parts.query).items()}
    assert f"{parts.scheme}://{parts.netloc}{parts.path}" == "https://pay.fk.money/"
    assert created.provider_payment_id == "154"
    assert query["m"] == MID
    assert query["oa"] == "120.00"
    assert query["currency"] == "RUB"
    assert query["o"] == "154"
    assert query["s"] == md5(f"{MID}:120.00:{S1}:RUB:154")


async def test_create_payment_signature_matches_documentation_example():
    # Пример из документации: md5('7012:100.11:secret:RUB:154').
    fk = FreeKassaProvider(MID, "secret", S2)
    created = await fk.create_payment(payment(amount_kopecks=10_011), "x")

    assert parse_qs(urlsplit(created.confirmation_url).query)["s"] == [
        md5("7012:100.11:secret:RUB:154")
    ]


def test_provider_requires_all_keys():
    for args in [("", S1, S2), (MID, "", S2), (MID, S1, "")]:
        with pytest.raises(ValueError):
            FreeKassaProvider(*args)


# --- уведомления ---


async def test_valid_notification_gives_paid_event_with_amount():
    event = await provider().parse_webhook(notification(), {"x-client-ip": FK_IP})

    assert event is not None
    assert event.provider_payment_id == "154"
    assert event.status == PaymentStatus.SUCCEEDED
    assert event.amount_kopecks == 12_000


async def test_amount_without_decimals_is_accepted():
    event = await provider().parse_webhook(notification(amount="120"), {"x-client-ip": FK_IP})

    assert event.amount_kopecks == 12_000


@pytest.mark.parametrize("ip", ["", "1.2.3.4", "127.0.0.1"])
async def test_foreign_ip_is_rejected(ip):
    with pytest.raises(InvalidWebhook, match="IP"):
        await provider().parse_webhook(notification(), {"x-client-ip": ip})


async def test_missing_ip_header_is_rejected():
    with pytest.raises(InvalidWebhook, match="IP"):
        await provider().parse_webhook(notification(), {})


@pytest.mark.parametrize("ip", DEFAULT_ALLOWED_IPS)
async def test_every_documented_ip_is_allowed(ip):
    assert await provider().parse_webhook(notification(), {"x-client-ip": ip}) is not None


async def test_signature_by_first_secret_is_rejected():
    body = notification(secret=S1)

    with pytest.raises(InvalidWebhook, match="signature"):
        await provider().parse_webhook(body, {"x-client-ip": FK_IP})


async def test_tampered_amount_breaks_signature():
    body = notification().replace(b"AMOUNT=120.00", b"AMOUNT=1.00")

    with pytest.raises(InvalidWebhook, match="signature"):
        await provider().parse_webhook(body, {"x-client-ip": FK_IP})


async def test_foreign_merchant_is_rejected():
    body = notification(MERCHANT_ID="9999")

    with pytest.raises(InvalidWebhook, match="MERCHANT_ID"):
        await provider().parse_webhook(body, {"x-client-ip": FK_IP})


@pytest.mark.parametrize("missing", ["MERCHANT_ID", "AMOUNT", "MERCHANT_ORDER_ID", "SIGN"])
async def test_missing_field_is_rejected(missing):
    fields = parse_qs(notification().decode())
    del fields[missing]
    body = urlencode({k: v[0] for k, v in fields.items()}).encode()

    with pytest.raises(InvalidWebhook, match=missing):
        await provider().parse_webhook(body, {"x-client-ip": FK_IP})


async def test_garbage_body_is_rejected():
    with pytest.raises(InvalidWebhook):
        await provider().parse_webhook(b"\xff\xfe", {"x-client-ip": FK_IP})


async def test_header_names_are_case_insensitive():
    event = await provider().parse_webhook(notification(), {"X-Client-IP": FK_IP})

    assert event is not None


# --- повторное уведомление и сверка суммы в сервисе ---


class FakePayments:
    def __init__(self, payment_: Payment) -> None:
        self.payment = payment_

    async def get_for_update(self, provider_name: str, provider_payment_id: str):
        assert provider_name == "freekassa"
        return self.payment if provider_payment_id == self.payment.provider_payment_id else None

    async def mark_succeeded(self, payment_: Payment, at: datetime) -> None:
        payment_.status = PaymentStatus.SUCCEEDED
        payment_.paid_at = at

    async def mark_canceled(self, payment_: Payment) -> None:
        payment_.status = PaymentStatus.CANCELED


class FakeUsers:
    async def get_by_id(self, user_id: int) -> User:
        return User(id=user_id, telegram_id=555)


def make_service(payment_: Payment):
    session = AsyncMock()
    subscriptions = AsyncMock()
    subscriptions.activate_plan.return_value = SimpleNamespace(
        expire_at=datetime(2026, 12, 1, tzinfo=UTC), subscription_url="https://sub/x"
    )
    service = PaymentService(session, provider(), subscriptions)
    service.payments = FakePayments(payment_)
    service.users = FakeUsers()
    return service, subscriptions


async def test_repeated_notification_does_not_extend_twice():
    service, subscriptions = make_service(payment())
    headers = {"x-client-ip": FK_IP}

    first = await service.handle_event(await provider().parse_webhook(notification(), headers))
    second = await service.handle_event(await provider().parse_webhook(notification(), headers))

    assert first is not None
    assert second is None
    subscriptions.activate_plan.assert_awaited_once()


async def test_wrong_amount_does_not_grant_access():
    service, subscriptions = make_service(payment(amount_kopecks=33_000))

    event = await provider().parse_webhook(notification(amount="120.00"), {"x-client-ip": FK_IP})
    paid = await service.handle_event(event)

    assert paid is None
    subscriptions.activate_plan.assert_not_awaited()


# --- эндпоинт: ответ YES и IP клиента ---


@pytest.fixture
def stub_service():
    stub = SimpleNamespace(handle_event=AsyncMock(return_value=None))
    app.dependency_overrides[deps.get_webhook_payment_service] = lambda: stub
    app.dependency_overrides[deps.get_telegram_client] = lambda: SimpleNamespace()
    yield stub
    app.dependency_overrides.clear()


@pytest.fixture
def configured(monkeypatch):
    monkeypatch.setattr(settings, "freekassa_merchant_id", MID)
    monkeypatch.setattr(settings, "freekassa_secret1", S1)
    monkeypatch.setattr(settings, "freekassa_secret2", S2)
    # TestClient показывает клиента как «testclient».
    monkeypatch.setattr(settings, "freekassa_allowed_ips", "testclient")


def send(body: bytes, headers: dict[str, str] | None = None):
    client = TestClient(app)  # без `with`: lifespan (панель, Telegram) не запускается
    return client.post(
        "/api/v1/payments/webhook/freekassa",
        content=body,
        headers={"Content-Type": "application/x-www-form-urlencoded", **(headers or {})},
    )


def test_endpoint_answers_yes_and_applies_event(stub_service, configured):
    resp = send(notification())

    assert resp.status_code == 200
    assert resp.text == "YES"
    assert resp.headers["content-type"].startswith("text/plain")
    stub_service.handle_event.assert_awaited_once()
    event = stub_service.handle_event.await_args.args[0]
    assert (event.provider_payment_id, event.amount_kopecks) == ("154", 12_000)


def test_endpoint_answers_yes_again_for_a_repeat(stub_service, configured):
    # Сервис на повтор возвращает None (платёж уже оплачен) — ответ всё равно YES.
    assert send(notification()).text == "YES"
    assert send(notification()).text == "YES"


def test_client_cannot_fake_the_ip_header(stub_service, configured, monkeypatch):
    monkeypatch.setattr(settings, "freekassa_allowed_ips", FK_IP)

    resp = send(notification(), {"X-Client-IP": FK_IP})

    assert resp.status_code == 400
    stub_service.handle_event.assert_not_awaited()


def test_endpoint_rejects_bad_signature(stub_service, configured):
    resp = send(notification(secret="wrong"))

    assert resp.status_code == 400
    assert resp.text != "YES"
    stub_service.handle_event.assert_not_awaited()


def test_unconfigured_freekassa_gives_404(stub_service, monkeypatch):
    monkeypatch.setattr(settings, "freekassa_secret2", "")

    assert send(notification()).status_code == 404
