"""Тесты RollyPayProvider: создание платежа (на заглушке HTTP) и разбор вебхуков."""

import hashlib
import hmac
import json

import httpx
import pytest

from app.integrations.payments.exceptions import InvalidWebhook, PaymentProviderError
from app.integrations.payments.rollypay import RollyPayProvider, format_amount, parse_amount
from app.models.payment import Payment, PaymentStatus

SECRET = "whsec_test"
API_KEY = "key_test"


def make_provider(test: bool = False, transport: httpx.AsyncBaseTransport | None = None):
    return RollyPayProvider(API_KEY, SECRET, test=test, transport=transport)


def signed(payload: dict, ts: str = "1790000000", secret: str = SECRET) -> tuple[bytes, dict]:
    """Тело вебхука и заголовки с верной подписью."""
    body = json.dumps(payload).encode()
    sig = hmac.new(secret.encode(), ts.encode() + b"." + body, hashlib.sha256).hexdigest()
    return body, {"x-signature": sig, "x-timestamp": ts}


def event(event_type: str, status: str, **extra) -> dict:
    return {
        "event_type": event_type,
        "payment_id": "pay_1",
        "order_id": "7",
        "status": status,
        "amount": "120.00",
        "currency": "RUB",
        "test": False,
    } | extra


@pytest.mark.parametrize(
    ("kopecks", "expected"),
    [(12_000, "120.00"), (108_000, "1080.00"), (5, "0.05"), (199, "1.99"), (0, "0.00")],
)
def test_format_amount_has_no_float_artifacts(kopecks, expected):
    assert format_amount(kopecks) == expected


@pytest.mark.parametrize(
    ("value", "kopecks"), [("120.00", 12_000), ("120", 12_000), ("0.05", 5), ("1500.5", 150_050)]
)
def test_parse_amount(value, kopecks):
    assert parse_amount(value) == kopecks


@pytest.mark.parametrize("value", ["abc", "-1.00", "1.234", "NaN", "Infinity", 120, None, ""])
def test_parse_amount_rejects_garbage(value):
    with pytest.raises(InvalidWebhook):
        parse_amount(value)


def test_empty_secret_is_refused():
    with pytest.raises(ValueError):
        RollyPayProvider("key", "")


async def test_valid_signature_paid():
    body, headers = signed(event("payment.paid", "paid"))
    result = await make_provider().parse_webhook(body, headers)
    assert result is not None
    assert result.provider_payment_id == "pay_1"
    assert result.status == PaymentStatus.SUCCEEDED
    assert result.amount_kopecks == 12_000


async def test_headers_are_case_insensitive():
    body, headers = signed(event("payment.paid", "paid"))
    upper = {"X-Signature": headers["x-signature"], "X-Timestamp": headers["x-timestamp"]}
    assert await make_provider().parse_webhook(body, upper) is not None


async def test_wrong_signature():
    body, headers = signed(event("payment.paid", "paid"))
    headers["x-signature"] = "0" * 64
    with pytest.raises(InvalidWebhook):
        await make_provider().parse_webhook(body, headers)


async def test_signature_made_with_other_secret():
    body, headers = signed(event("payment.paid", "paid"), secret="other")
    with pytest.raises(InvalidWebhook):
        await make_provider().parse_webhook(body, headers)


async def test_signature_covers_timestamp_and_body():
    body, headers = signed(event("payment.paid", "paid"))
    with pytest.raises(InvalidWebhook):
        await make_provider().parse_webhook(body, headers | {"x-timestamp": "1790000001"})
    with pytest.raises(InvalidWebhook):
        await make_provider().parse_webhook(body.replace(b"120.00", b"1.00"), headers)


@pytest.mark.parametrize("missing", ["x-signature", "x-timestamp"])
async def test_missing_headers(missing):
    body, headers = signed(event("payment.paid", "paid"))
    del headers[missing]
    with pytest.raises(InvalidWebhook):
        await make_provider().parse_webhook(body, headers)


async def test_no_headers_at_all():
    body = json.dumps(event("payment.paid", "paid")).encode()
    with pytest.raises(InvalidWebhook):
        await make_provider().parse_webhook(body, {})


async def test_non_ascii_signature_does_not_crash():
    body, headers = signed(event("payment.paid", "paid"))
    headers["x-signature"] = "подпись"
    with pytest.raises(InvalidWebhook):
        await make_provider().parse_webhook(body, headers)


async def test_signed_garbage_body_is_invalid():
    ts = "1"
    body = b"not json"
    sig = hmac.new(SECRET.encode(), ts.encode() + b"." + body, hashlib.sha256).hexdigest()
    with pytest.raises(InvalidWebhook):
        await make_provider().parse_webhook(body, {"x-signature": sig, "x-timestamp": ts})


@pytest.mark.parametrize("event_type", ["payment.canceled", "payment.expired"])
async def test_canceled_and_expired_cancel_the_payment(event_type):
    body, headers = signed(event(event_type, "canceled"))
    result = await make_provider().parse_webhook(body, headers)
    assert result is not None
    assert result.status == PaymentStatus.CANCELED
    assert result.provider_payment_id == "pay_1"


async def test_created_is_ignored():
    body, headers = signed(event("payment.created", "created"))
    assert await make_provider().parse_webhook(body, headers) is None


@pytest.mark.parametrize(
    "event_type", ["payment.chargeback", "payment.refunded", "refund_request.completed"]
)
async def test_refund_like_events_need_manual_check(event_type, caplog):
    body, headers = signed(event(event_type, "refunded"))
    with caplog.at_level("WARNING"):
        assert await make_provider().parse_webhook(body, headers) is None
    assert "needs manual check" in caplog.text


async def test_unknown_event_is_ignored():
    body, headers = signed(event("payout.completed", "done"))
    assert await make_provider().parse_webhook(body, headers) is None


async def test_test_event_ignored_when_test_mode_is_off():
    body, headers = signed(event("payment.paid", "paid", test=True))
    assert await make_provider(test=False).parse_webhook(body, headers) is None


async def test_test_header_ignored_when_test_mode_is_off():
    body, headers = signed(event("payment.paid", "paid"))
    headers["X-Test-Mode"] = "true"
    assert await make_provider(test=False).parse_webhook(body, headers) is None


async def test_test_event_accepted_when_test_mode_is_on():
    body, headers = signed(event("payment.paid", "paid", test=True))
    result = await make_provider(test=True).parse_webhook(body, headers)
    assert result is not None
    assert result.status == PaymentStatus.SUCCEEDED


async def test_test_event_with_bad_signature_is_invalid_not_silently_ignored():
    body, headers = signed(event("payment.paid", "paid", test=True))
    headers["x-signature"] = "0" * 64
    with pytest.raises(InvalidWebhook):
        await make_provider(test=False).parse_webhook(body, headers)


async def test_paid_without_amount_is_invalid():
    payload = event("payment.paid", "paid")
    del payload["amount"]
    body, headers = signed(payload)
    with pytest.raises(InvalidWebhook):
        await make_provider().parse_webhook(body, headers)


async def test_paid_without_payment_id_is_invalid():
    body, headers = signed(event("payment.paid", "paid", payment_id=""))
    with pytest.raises(InvalidWebhook):
        await make_provider().parse_webhook(body, headers)


def payment(amount_kopecks: int = 12_000) -> Payment:
    return Payment(id=7, user_id=1, plan="1m", amount_kopecks=amount_kopecks, provider="rollypay")


async def test_create_payment_request_and_response():
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(
            200,
            json={"payment_id": "pay_9", "pay_url": "https://pay.example/tok", "status": "created"},
        )

    provider = make_provider(test=True, transport=httpx.MockTransport(handler))
    created = await provider.create_payment(payment(12_000), "Climb VPN — 1 месяц")

    assert created.provider_payment_id == "pay_9"
    assert created.confirmation_url == "https://pay.example/tok"
    request = seen[0]
    assert request.method == "POST"
    assert str(request.url) == "https://rollypay.io/api/v1/payments"
    assert request.headers["x-api-key"] == API_KEY
    assert json.loads(request.content) == {
        "amount": "120.00",
        "payment_currency": "RUB",
        "order_id": "7",
        "description": "Climb VPN — 1 месяц",
        "test": True,
    }


async def test_nonce_is_new_for_every_request():
    nonces: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        nonces.append(request.headers["x-nonce"])
        return httpx.Response(200, json={"payment_id": "p", "pay_url": "u"})

    provider = make_provider(transport=httpx.MockTransport(handler))
    await provider.create_payment(payment(), "d")
    await provider.create_payment(payment(), "d")

    assert len(set(nonces)) == 2


@pytest.mark.parametrize("status", [400, 401, 500])
async def test_create_payment_non_2xx(status):
    transport = httpx.MockTransport(lambda r: httpx.Response(status, text="nope"))
    with pytest.raises(PaymentProviderError):
        await make_provider(transport=transport).create_payment(payment(), "d")


async def test_create_payment_network_error():
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectTimeout("boom")

    with pytest.raises(PaymentProviderError):
        await make_provider(transport=httpx.MockTransport(handler)).create_payment(payment(), "d")


@pytest.mark.parametrize(
    "body", [{}, {"payment_id": "p"}, {"pay_url": "u"}, {"payment_id": "", "pay_url": "u"}]
)
async def test_create_payment_unexpected_response(body):
    transport = httpx.MockTransport(lambda r: httpx.Response(200, json=body))
    with pytest.raises(PaymentProviderError):
        await make_provider(transport=transport).create_payment(payment(), "d")


async def test_api_key_is_not_in_error_message():
    transport = httpx.MockTransport(lambda r: httpx.Response(500, text="oops"))
    with pytest.raises(PaymentProviderError) as exc_info:
        await make_provider(transport=transport).create_payment(payment(), "d")
    assert API_KEY not in str(exc_info.value)
