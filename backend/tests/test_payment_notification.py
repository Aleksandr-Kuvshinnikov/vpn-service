"""Тесты уведомления об оплате: баннер, кнопка «Скопировать ключ» (copy_text), длинные ссылки."""

from datetime import UTC, datetime
from unittest.mock import AsyncMock

import pytest

from app.api.v1 import payments
from app.api.v1.payments import COPY_TEXT_MAX_LEN, notify_payment_received
from app.services.payment import PaidPayment

EXPIRE_AT = datetime(2026, 12, 1, tzinfo=UTC)
SUB_URL = "https://sub.example.com/api/sub/token"


@pytest.fixture
def banner(monkeypatch):
    payments._paid_banner.cache_clear()
    monkeypatch.setattr(payments, "_paid_banner", lambda: b"png-bytes")


@pytest.fixture
def no_banner(monkeypatch):
    monkeypatch.setattr(payments, "_paid_banner", lambda: None)


async def test_notification_is_photo_with_copy_button(banner):
    telegram = AsyncMock()
    paid = PaidPayment(telegram_id=555, expire_at=EXPIRE_AT, subscription_url=SUB_URL)

    await notify_payment_received(telegram, paid)

    chat_id, photo, text, markup, _ = telegram.send_photo.await_args.args
    assert chat_id == 555 and photo == b"png-bytes"
    assert "01.12.2026" in text and "<b>Оплата получена</b>" in text
    first_row, second_row = markup["inline_keyboard"]
    assert first_row[0]["copy_text"] == {"text": SUB_URL}
    assert first_row[0]["style"] == "primary"
    assert [b["callback_data"] for b in second_row] == ["key", "howto"]
    telegram.send_message.assert_not_awaited()


async def test_long_url_is_sent_without_copy_button(banner):
    telegram = AsyncMock()
    url = "https://sub.example.com/" + "a" * COPY_TEXT_MAX_LEN
    paid = PaidPayment(telegram_id=555, expire_at=EXPIRE_AT, subscription_url=url)

    await notify_payment_received(telegram, paid)

    markup = telegram.send_photo.await_args.args[3]
    assert len(markup["inline_keyboard"]) == 1
    assert "copy_text" not in markup["inline_keyboard"][0][0]


async def test_without_banner_falls_back_to_text(no_banner):
    telegram = AsyncMock()
    paid = PaidPayment(telegram_id=555, expire_at=EXPIRE_AT, subscription_url=SUB_URL)

    await notify_payment_received(telegram, paid)

    telegram.send_photo.assert_not_awaited()
    chat_id, text, markup = telegram.send_message.await_args.args
    assert chat_id == 555 and "Оплата получена" in text
    assert markup["inline_keyboard"][0][0]["copy_text"] == {"text": SUB_URL}


async def test_no_telegram_id_sends_nothing(banner):
    telegram = AsyncMock()
    paid = PaidPayment(telegram_id=None, expire_at=EXPIRE_AT, subscription_url=SUB_URL)

    await notify_payment_received(telegram, paid)

    telegram.send_photo.assert_not_awaited()
    telegram.send_message.assert_not_awaited()


def test_real_banner_file_exists():
    payments._paid_banner.cache_clear()
    assert payments._paid_banner() is not None
