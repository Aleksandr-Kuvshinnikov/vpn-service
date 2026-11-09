"""Тесты канала app: цены, создание платежа с адресами возврата, RollyPay, настройки, письма."""

import json
import smtplib
from types import SimpleNamespace
from typing import ClassVar
from unittest.mock import AsyncMock

import httpx
import pytest
from pydantic import ValidationError

from app.api.deps import build_email_sender
from app.core.config import Settings, settings
from app.core.email import mask_email, normalize_email
from app.core.plans import APP_PRICES_KOPECKS, PLANS, Channel, Plan, price_kopecks
from app.integrations.email.console import ConsoleEmailSender
from app.integrations.email.exceptions import EmailError
from app.integrations.email.smtp import SmtpEmailSender
from app.integrations.payments.base import CreatedPayment, ReturnUrls
from app.integrations.payments.rollypay import RollyPayProvider
from app.models import User
from app.models.payment import Payment
from app.services.payment import PaymentService
from app.services.subscription import SubscriptionService

# --- цены ---


def test_prices_by_channel():
    assert [price_kopecks(p, Channel.BOT) for p in Plan] == [12_000, 33_000, 60_000, 108_000]
    assert [price_kopecks(p, Channel.APP) for p in Plan] == [22_000, 59_000, 109_000, 199_000]
    assert set(APP_PRICES_KOPECKS) == set(PLANS)


# --- создание платежа ---


class FakePayments:
    def __init__(self) -> None:
        self.created: Payment | None = None

    async def create(self, user_id, plan, amount_kopecks, provider, channel="bot"):
        self.created = Payment(
            id=1,
            user_id=user_id,
            plan=plan,
            amount_kopecks=amount_kopecks,
            provider=provider,
            channel=channel,
        )
        return self.created

    async def set_provider_payment_id(self, payment, provider_payment_id):
        payment.provider_payment_id = provider_payment_id


def make_service():
    provider = SimpleNamespace(name="rollypay")
    provider.create_payment = AsyncMock(return_value=CreatedPayment("p1", "https://pay/x"))
    session = AsyncMock()
    service = PaymentService(session, provider, AsyncMock())
    service.payments = FakePayments()
    return service, provider


async def test_app_payment_has_app_price_channel_and_return_urls():
    service, provider = make_service()

    url = await service.create_payment(User(id=3), Plan.M1, Channel.APP)

    assert url == "https://pay/x"
    assert service.payments.created.amount_kopecks == 22_000
    assert service.payments.created.channel == "app"
    urls = provider.create_payment.await_args.kwargs["return_urls"]
    assert urls == ReturnUrls("https://makefuture.space/paid", "https://makefuture.space/paid-fail")


async def test_bot_payment_keeps_bot_price_and_no_return_urls():
    service, provider = make_service()

    await service.create_payment(User(id=3), Plan.M3)

    assert service.payments.created.amount_kopecks == 33_000
    assert service.payments.created.channel == "bot"
    assert provider.create_payment.await_args.kwargs["return_urls"] is None


# --- RollyPay ---


def rollypay(handler) -> RollyPayProvider:
    return RollyPayProvider(
        api_key="key",
        signing_secret="whsec",
        transport=httpx.MockTransport(handler),
    )


async def test_rollypay_sends_return_urls_only_when_given():
    bodies: list[dict] = []

    def handler(request: httpx.Request) -> httpx.Response:
        bodies.append(json.loads(request.content))
        return httpx.Response(200, json={"payment_id": "p", "pay_url": "https://pay/u"})

    provider = rollypay(handler)
    payment = Payment(id=1, amount_kopecks=22_000)

    await provider.create_payment(payment, "d")
    await provider.create_payment(
        payment, "d", ReturnUrls("https://s.example/ok", "https://s.example/no")
    )

    assert "success_redirect_url" not in bodies[0]
    assert "fail_redirect_url" not in bodies[0]
    assert bodies[1]["success_redirect_url"] == "https://s.example/ok"
    assert bodies[1]["fail_redirect_url"] == "https://s.example/no"
    assert bodies[1]["amount"] == "220.00"


# --- почта, настройки, панель ---


def test_normalize_and_mask_email():
    assert normalize_email("  Alex@Example.COM ") == "alex@example.com"
    assert mask_email("alex@gmail.com") == "a***@gmail.com"
    assert mask_email("broken") == "***"


def test_panel_description_for_app_user_has_full_email():
    app_user = User(id=18, email="alex@gmail.com")
    tg_user = User(id=19, telegram_id=5, telegram_username="nick")
    nobody = User(id=20, telegram_id=6)

    describe = SubscriptionService._panel_description

    assert describe(app_user) == "alex@gmail.com | id 18"
    assert SubscriptionService._panel_email(app_user) == "alex@gmail.com"
    assert SubscriptionService._panel_email(tg_user) is None
    assert describe(tg_user) == "@nick | id 19"
    assert describe(nobody) == "id 20"


@pytest.mark.parametrize(
    ("enabled", "only_for", "email", "expected"),
    [
        (False, "", "a@x.com", False),
        (True, "", "a@x.com", True),
        (True, "", None, True),
        (True, "a@x.com", "A@X.com", True),
        (True, "a@x.com", "b@x.com", False),
        (True, "a@x.com", None, False),
        (True, " a@x.com , b@x.com ", "b@x.com", True),
    ],
)
def test_app_payments_allowed_for(monkeypatch, enabled, only_for, email, expected):
    monkeypatch.setattr(settings, "payments_enabled", enabled)
    monkeypatch.setattr(settings, "app_payments_only_for", only_for)

    assert settings.app_payments_allowed_for(email) is expected


def test_app_only_for_list_is_validated_at_startup():
    with pytest.raises(ValidationError):
        Settings(app_payments_only_for="not-an-email")
    assert Settings(app_payments_only_for="A@x.com").app_payments_only_for_emails == {"a@x.com"}


def test_email_sender_selection(monkeypatch):
    monkeypatch.setattr(settings, "email_sender", "")
    assert build_email_sender() is None

    monkeypatch.setattr(settings, "email_sender", "console")
    monkeypatch.setattr(settings, "app_env", "prod")
    assert build_email_sender() is None  # код в лог только в dev

    monkeypatch.setattr(settings, "app_env", "dev")
    assert isinstance(build_email_sender(), ConsoleEmailSender)

    monkeypatch.setattr(settings, "email_sender", "smtp")
    monkeypatch.setattr(settings, "smtp_host", "")
    assert build_email_sender() is None

    monkeypatch.setattr(settings, "smtp_host", "smtp.example.com")
    monkeypatch.setattr(settings, "smtp_from", "no-reply@example.com")
    assert isinstance(build_email_sender(), SmtpEmailSender)


class FakeSmtp:
    instances: ClassVar[list["FakeSmtp"]] = []
    fail = False

    def __init__(self, host, port, timeout=None, context=None):
        self.calls: list[str] = []
        self.message = None
        FakeSmtp.instances.append(self)

    def __enter__(self):
        if FakeSmtp.fail:
            raise smtplib.SMTPConnectError(421, "no")
        return self

    def __exit__(self, *exc):
        return False

    def starttls(self, context=None):
        self.calls.append("starttls")

    def login(self, user, password):
        self.calls.append("login")

    def send_message(self, message):
        self.calls.append("send")
        self.message = message


async def test_smtp_sender_sends_with_starttls_and_login(monkeypatch):
    FakeSmtp.instances.clear()
    FakeSmtp.fail = False
    monkeypatch.setattr(smtplib, "SMTP", FakeSmtp)
    sender = SmtpEmailSender("smtp.example.com", 587, "user", "pw", "no-reply@example.com")

    await sender.send("alex@example.com", "Код для входа в Climb", "Код: 123456")

    smtp = FakeSmtp.instances[0]
    assert smtp.calls == ["starttls", "login", "send"]
    assert smtp.message["To"] == "alex@example.com"
    assert smtp.message["From"] == "no-reply@example.com"
    assert "123456" in smtp.message.get_content()


async def test_smtp_failure_becomes_email_error_without_details(monkeypatch):
    FakeSmtp.instances.clear()
    FakeSmtp.fail = True
    monkeypatch.setattr(smtplib, "SMTP", FakeSmtp)
    sender = SmtpEmailSender("smtp.example.com", 587, "user", "pw", "no-reply@example.com")

    with pytest.raises(EmailError) as info:
        await sender.send("alex@example.com", "s", "t")

    assert "alex@example.com" not in str(info.value)
    FakeSmtp.fail = False


def test_smtp_sender_requires_host_and_sender():
    with pytest.raises(ValueError):
        SmtpEmailSender("", 587, "", "", "no-reply@example.com")
    with pytest.raises(ValueError):
        SmtpEmailSender("smtp.example.com", 587, "", "", "")
    with pytest.raises(ValueError):
        SmtpEmailSender("smtp.example.com", 587, "", "", "a@b.c", security="plain")
