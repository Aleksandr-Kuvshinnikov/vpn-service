"""Тесты отправителя писем через Yandex Cloud Postbox: запросы идут в MockTransport, сети нет."""

import json
import logging
from datetime import UTC, datetime

import httpx
import pytest

from app.api.deps import build_email_sender
from app.core.config import settings
from app.integrations.email.exceptions import EmailError
from app.integrations.email.postbox import (
    SEND_PATH,
    PostboxEmailSender,
    sigv4_signature,
)

KEY_ID = "YCAJEexampleKeyId"
SECRET = "secret-key-value-123"
NOW = datetime(2026, 11, 7, 12, 0, 0, tzinfo=UTC)


def make_sender(handler, **kwargs) -> PostboxEmailSender:
    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    return PostboxEmailSender(
        KEY_ID, SECRET, "no-reply@makefuture.space", client=client, now=lambda: NOW, **kwargs
    )


def ok_response() -> httpx.Response:
    return httpx.Response(200, json={"MessageId": "msg-1"})


def test_signature_matches_the_published_aws_test_vector():
    """Вектор get-vanilla из набора тестов AWS Signature V4 (общий для всех реализаций)."""
    signature, signed_headers, scope = sigv4_signature(
        method="GET",
        path="/",
        query="",
        headers={"Host": "example.amazonaws.com", "X-Amz-Date": "20150830T123600Z"},
        payload=b"",
        secret_key="wJalrXUtnFEMI/K7MDENG+bPxRfiCYEXAMPLEKEY",
        region="us-east-1",
        service="service",
        amz_date="20150830T123600Z",
    )

    assert signed_headers == "host;x-amz-date"
    assert scope == "20150830/us-east-1/service/aws4_request"
    assert signature == "5fa00fa31553b73ebf1942676e86291e8372ff2a2260956d9b8aae1d763fbf31"


async def test_sends_expected_request():
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return ok_response()

    await make_sender(handler).send("alex@example.com", "Код для входа в Climb", "Код: 123456")

    request = seen[0]
    assert request.method == "POST"
    assert str(request.url) == "https://postbox.cloud.yandex.net" + SEND_PATH
    auth = request.headers["Authorization"]
    assert auth.startswith(
        f"AWS4-HMAC-SHA256 Credential={KEY_ID}/20261107/ru-central1/ses/aws4_request"
    )
    assert "SignedHeaders=content-type;host;x-amz-date" in auth
    assert request.headers["X-Amz-Date"] == "20261107T120000Z"
    assert SECRET not in auth
    body = json.loads(request.content)
    assert body["FromEmailAddress"] == "Climb <no-reply@makefuture.space>"
    assert body["Destination"] == {"ToAddresses": ["alex@example.com"]}
    simple = body["Content"]["Simple"]
    assert simple["Subject"]["Data"] == "Код для входа в Climb"
    assert simple["Body"] == {"Text": {"Data": "Код: 123456", "Charset": "UTF-8"}}
    assert "Html" not in simple["Body"]


async def test_signature_depends_on_the_body():
    sigs: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        sigs.append(request.headers["Authorization"].rsplit("Signature=", 1)[1])
        return ok_response()

    sender = make_sender(handler)
    await sender.send("a@example.com", "s", "one")
    await sender.send("a@example.com", "s", "two")

    assert sigs[0] != sigs[1]


async def test_rejection_does_not_leak_recipient_or_keys(caplog):
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            400, json={"Code": "BadRequestException", "message": "alex@example.com"}
        )

    with caplog.at_level(logging.DEBUG), pytest.raises(EmailError) as exc:
        await make_sender(handler).send("alex@example.com", "s", "t")

    text = str(exc.value) + caplog.text
    assert "HTTP 400" in str(exc.value)
    assert "BadRequestException" in str(exc.value)
    assert "alex@example.com" not in text
    assert SECRET not in text and KEY_ID not in text


async def test_network_error_becomes_email_error():
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectTimeout("alex@example.com")

    with pytest.raises(EmailError) as exc:
        await make_sender(handler).send("alex@example.com", "s", "t")

    assert "alex@example.com" not in str(exc.value)


async def test_non_json_error_body_is_handled():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(502, text="<html>bad gateway</html>")

    with pytest.raises(EmailError, match="HTTP 502"):
        await make_sender(handler).send("a@example.com", "s", "t")


def test_requires_keys_and_sender():
    with pytest.raises(ValueError):
        PostboxEmailSender("", SECRET, "no-reply@makefuture.space")
    with pytest.raises(ValueError):
        PostboxEmailSender(KEY_ID, "", "no-reply@makefuture.space")
    with pytest.raises(ValueError):
        PostboxEmailSender(KEY_ID, SECRET, "")


def test_builder_returns_postbox_sender_only_with_keys(monkeypatch):
    monkeypatch.setattr(settings, "email_sender", "postbox")
    monkeypatch.setattr(settings, "postbox_access_key_id", "")
    monkeypatch.setattr(settings, "postbox_secret_access_key", "")
    assert build_email_sender() is None

    monkeypatch.setattr(settings, "postbox_access_key_id", KEY_ID)
    monkeypatch.setattr(settings, "postbox_secret_access_key", SECRET)
    assert isinstance(build_email_sender(), PostboxEmailSender)
