"""Тесты уведомления об оплате: кнопка «Скопировать ключ» (copy_text) и обход ограничения длины."""

from datetime import UTC, datetime
from unittest.mock import AsyncMock

from app.api.v1.payments import COPY_TEXT_MAX_LEN, notify_payment_received
from app.services.payment import PaidPayment

EXPIRE_AT = datetime(2026, 12, 1, tzinfo=UTC)
SUB_URL = "https://sub.example.com/api/sub/token"


async def test_notification_has_copy_button():
    telegram = AsyncMock()
    paid = PaidPayment(telegram_id=555, expire_at=EXPIRE_AT, subscription_url=SUB_URL)

    await notify_payment_received(telegram, paid)

    chat_id, text, markup = telegram.send_message.await_args.args
    assert chat_id == 555
    assert "01.12.2026" in text
    assert "Скопировать ключ" in text
    first_row, second_row = markup["inline_keyboard"]
    assert first_row[0]["copy_text"] == {"text": SUB_URL}
    assert second_row[0]["callback_data"] == "key"


async def test_long_url_is_sent_without_copy_button():
    telegram = AsyncMock()
    url = "https://sub.example.com/" + "a" * COPY_TEXT_MAX_LEN
    paid = PaidPayment(telegram_id=555, expire_at=EXPIRE_AT, subscription_url=url)

    await notify_payment_received(telegram, paid)

    _, text, markup = telegram.send_message.await_args.args
    assert markup is None
    assert "Скопировать" not in text


async def test_no_telegram_id_sends_nothing():
    telegram = AsyncMock()
    paid = PaidPayment(telegram_id=None, expire_at=EXPIRE_AT, subscription_url=SUB_URL)

    await notify_payment_received(telegram, paid)

    telegram.send_message.assert_not_awaited()
