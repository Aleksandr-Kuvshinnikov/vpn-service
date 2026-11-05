"""Тесты отправщика писем через Unisender Go: запросы идут в MockTransport, сеть не нужна."""

import json
import logging

import httpx
import pytest

from app.api.deps import build_email_sender
from app.core.config import settings
from app.integrations.email.exceptions import EmailError
from app.integrations.email.smtp import SmtpEmailSender
from app.integrations.email.unisender import SEND_PATH, UnisenderGoEmailSender

KEY = "secret-key-123"


def make_sender(handler, **kwargs) -> UnisenderGoEmailSender:
    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    return UnisenderGoEmailSender(KEY, "no-reply@climb.test", client=client, **kwargs)


def ok_response(**extra) -> httpx.Response:
    return httpx.Response(
        200, json={"status": "success", "job_id": "job-1", "emails": ["a@b.test"], **extra}
    )


async def test_sends_expected_request():
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return ok_response()

    await make_sender(handler).send("alex@example.com", "Код для входа в Climb", "Код: 123456")

    request = seen[0]
    assert request.method == "POST"
    assert str(request.url) == "https://goapi.unisender.ru" + SEND_PATH
    assert request.headers["X-API-KEY"] == KEY
    message = json.loads(request.content)["message"]
    assert message["recipients"] == [{"email": "alex@example.com"}]
    assert message["subject"] == "Код для входа в Climb"
    assert message["from_email"] == "no-reply@climb.test"
    assert message["from_name"] == "Climb"
    assert message["body"] == {"plaintext": "Код: 123456"}
    assert "skip_unsubscribe" not in message


async def test_key_is_not_in_the_body():
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return ok_response()

    await make_sender(handler).send("a@b.test", "s", "t")

    assert KEY not in seen[0].content.decode()


async def test_custom_base_url_and_sender_name():
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return ok_response()

    sender = make_sender(handler, base_url="https://go1.unisender.ru/", from_name="Climb Support")
    await sender.send("a@b.test", "s", "t")

    assert str(seen[0].url) == "https://go1.unisender.ru" + SEND_PATH
    assert json.loads(seen[0].content)["message"]["from_name"] == "Climb Support"


@pytest.mark.parametrize("status", [400, 401, 403, 429, 500, 503])
async def test_http_errors_become_email_error_without_details(status):
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(status, text=f"details for alex@example.com {KEY}")

    with pytest.raises(EmailError) as info:
        await make_sender(handler).send("alex@example.com", "s", "t")

    assert str(status) in str(info.value)
    assert "alex@example.com" not in str(info.value)
    assert KEY not in str(info.value)


async def test_error_status_in_body():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"status": "error", "message": "x@y.test", "code": 204})

    with pytest.raises(EmailError) as info:
        await make_sender(handler).send("x@y.test", "s", "t")

    assert "204" in str(info.value)
    assert "x@y.test" not in str(info.value)


async def test_failed_recipient_is_an_error_with_reason_only():
    def handler(request: httpx.Request) -> httpx.Response:
        return ok_response(failed_emails={"alex@example.com": "invalid"})

    with pytest.raises(EmailError) as info:
        await make_sender(handler).send("alex@example.com", "s", "t")

    assert "invalid" in str(info.value)
    assert "alex@example.com" not in str(info.value)


async def test_non_json_response():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, text="<html>")

    with pytest.raises(EmailError):
        await make_sender(handler).send("a@b.test", "s", "t")


async def test_network_failure_has_no_details():
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectTimeout("timed out for alex@example.com")

    with pytest.raises(EmailError) as info:
        await make_sender(handler).send("alex@example.com", "s", "t")

    assert "ConnectTimeout" in str(info.value)
    assert "alex@example.com" not in str(info.value)


async def test_success_is_logged_with_job_id_only(caplog):
    def handler(request: httpx.Request) -> httpx.Response:
        return ok_response()

    with caplog.at_level(logging.INFO):
        await make_sender(handler).send("alex@example.com", "s", "Код: 123456")

    assert "job-1" in caplog.text
    assert "alex@example.com" not in caplog.text
    assert "123456" not in caplog.text
    assert KEY not in caplog.text


def test_requires_key_and_sender():
    with pytest.raises(ValueError):
        UnisenderGoEmailSender("", "no-reply@climb.test")
    with pytest.raises(ValueError):
        UnisenderGoEmailSender(KEY, "")


def test_build_email_sender_selects_unisender(monkeypatch):
    monkeypatch.setattr(settings, "email_sender", "unisender")
    monkeypatch.setattr(settings, "unisender_api_key", "")
    monkeypatch.setattr(settings, "unisender_from_email", "")
    assert build_email_sender() is None

    monkeypatch.setattr(settings, "unisender_api_key", KEY)
    assert build_email_sender() is None  # нет адреса отправителя

    monkeypatch.setattr(settings, "unisender_from_email", "no-reply@climb.test")
    assert isinstance(build_email_sender(), UnisenderGoEmailSender)


def test_smtp_still_selectable(monkeypatch):
    monkeypatch.setattr(settings, "email_sender", "smtp")
    monkeypatch.setattr(settings, "smtp_host", "smtp.example.com")
    monkeypatch.setattr(settings, "smtp_from", "no-reply@example.com")

    assert isinstance(build_email_sender(), SmtpEmailSender)
