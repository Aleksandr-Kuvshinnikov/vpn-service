"""Тесты PaymentService.handle_event на заглушках: ни БД, ни панели, ни платёжки."""

from datetime import UTC, datetime
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from app.integrations.payments.base import PaymentEvent
from app.models import User
from app.models.payment import Payment, PaymentStatus
from app.services.payment import PaymentService

EXPIRE_AT = datetime(2026, 12, 1, tzinfo=UTC)
SUB_URL = "https://sub.example.com/api/sub/token"


class FakePayments:
    """Хранилище платежей в памяти с теми же методами, что у PaymentRepository."""

    def __init__(self, payment: Payment | None) -> None:
        self.payment = payment

    async def get_for_update(self, provider: str, provider_payment_id: str):
        return self.payment

    async def mark_succeeded(self, payment: Payment, at: datetime) -> None:
        payment.status = PaymentStatus.SUCCEEDED
        payment.paid_at = at

    async def mark_canceled(self, payment: Payment) -> None:
        payment.status = PaymentStatus.CANCELED


class FakeUsers:
    async def get_by_id(self, user_id: int) -> User:
        return User(id=user_id, telegram_id=555)


def make_service(payment: Payment | None):
    session = AsyncMock()
    subscriptions = AsyncMock()
    subscriptions.activate_plan.return_value = SimpleNamespace(
        expire_at=EXPIRE_AT, subscription_url=SUB_URL
    )
    service = PaymentService(session, SimpleNamespace(name="rollypay"), subscriptions)
    service.payments = FakePayments(payment)
    service.users = FakeUsers()
    return service, session, subscriptions


def pending(amount_kopecks: int = 12_000, status: str = PaymentStatus.PENDING) -> Payment:
    return Payment(
        id=1,
        user_id=1,
        plan="1m",
        amount_kopecks=amount_kopecks,
        status=status,
        provider="rollypay",
        provider_payment_id="pay_1",
    )


def paid_event(amount_kopecks: int | None = 12_000) -> PaymentEvent:
    return PaymentEvent("pay_1", PaymentStatus.SUCCEEDED, amount_kopecks)


async def test_paid_activates_plan_and_commits():
    payment = pending()
    service, session, subscriptions = make_service(payment)

    paid = await service.handle_event(paid_event())

    assert paid is not None
    assert paid.telegram_id == 555
    assert paid.expire_at == EXPIRE_AT
    assert paid.subscription_url == SUB_URL
    assert payment.status == PaymentStatus.SUCCEEDED
    subscriptions.activate_plan.assert_awaited_once()
    session.commit.assert_awaited_once()


async def test_amount_mismatch_does_not_activate(caplog):
    payment = pending(amount_kopecks=12_000)
    service, session, subscriptions = make_service(payment)

    with caplog.at_level("ERROR"):
        paid = await service.handle_event(paid_event(amount_kopecks=100))

    assert paid is None
    assert payment.status == PaymentStatus.PENDING
    subscriptions.activate_plan.assert_not_awaited()
    session.commit.assert_not_awaited()
    assert "needs manual check" in caplog.text


async def test_overpayment_with_commission_is_accepted_and_logged(caplog):
    """FreeKassa добавляет комиссию плательщику (120 → 127,20 ₽): доступ выдаём, разницу логируем."""
    payment = pending(amount_kopecks=12_000)
    service, _, subscriptions = make_service(payment)

    with caplog.at_level("WARNING"):
        paid = await service.handle_event(paid_event(amount_kopecks=12_720))

    assert paid is not None
    assert payment.status == PaymentStatus.SUCCEEDED
    subscriptions.activate_plan.assert_awaited_once()
    assert "difference 720" in caplog.text


async def test_event_without_amount_skips_the_check():
    """Платёжки без суммы в вебхуке (FakeProvider) работают как раньше."""
    service, _, subscriptions = make_service(pending())

    assert await service.handle_event(paid_event(amount_kopecks=None)) is not None
    subscriptions.activate_plan.assert_awaited_once()


async def test_repeated_paid_is_idempotent():
    service, session, subscriptions = make_service(pending())

    first = await service.handle_event(paid_event())
    second = await service.handle_event(paid_event())

    assert first is not None
    assert second is None
    subscriptions.activate_plan.assert_awaited_once()
    session.commit.assert_awaited_once()


async def test_canceled_marks_payment_without_activation():
    payment = pending()
    service, session, subscriptions = make_service(payment)

    result = await service.handle_event(PaymentEvent("pay_1", PaymentStatus.CANCELED))

    assert result is None
    assert payment.status == PaymentStatus.CANCELED
    subscriptions.activate_plan.assert_not_awaited()
    session.commit.assert_awaited_once()


async def test_late_paid_after_cancel_grants_access_when_amount_matches(caplog):
    payment = pending(status=PaymentStatus.CANCELED)
    service, session, subscriptions = make_service(payment)

    with caplog.at_level("WARNING"):
        paid = await service.handle_event(paid_event())

    assert paid is not None
    assert paid.expire_at == EXPIRE_AT
    assert paid.subscription_url == SUB_URL
    assert payment.status == PaymentStatus.SUCCEEDED
    assert payment.paid_at is not None
    subscriptions.activate_plan.assert_awaited_once()
    session.commit.assert_awaited_once()
    assert "late payment" in caplog.text


async def test_late_paid_is_idempotent():
    service, session, subscriptions = make_service(pending(status=PaymentStatus.CANCELED))

    assert await service.handle_event(paid_event()) is not None
    assert await service.handle_event(paid_event()) is None

    subscriptions.activate_plan.assert_awaited_once()
    session.commit.assert_awaited_once()


async def test_late_paid_with_wrong_amount_needs_manual_check(caplog):
    payment = pending(status=PaymentStatus.CANCELED)
    service, session, subscriptions = make_service(payment)

    with caplog.at_level("ERROR"):
        assert await service.handle_event(paid_event(amount_kopecks=100)) is None

    assert payment.status == PaymentStatus.CANCELED
    subscriptions.activate_plan.assert_not_awaited()
    session.commit.assert_not_awaited()
    assert "needs manual check" in caplog.text


async def test_late_paid_without_amount_is_not_granted(caplog):
    """Доступ по отменённому платежу выдаём только когда сумму можно сверить."""
    payment = pending(status=PaymentStatus.CANCELED)
    service, _, subscriptions = make_service(payment)

    with caplog.at_level("ERROR"):
        assert await service.handle_event(paid_event(amount_kopecks=None)) is None

    assert payment.status == PaymentStatus.CANCELED
    subscriptions.activate_plan.assert_not_awaited()
    assert "needs manual check" in caplog.text


async def test_repeated_cancel_of_canceled_payment_changes_nothing():
    payment = pending(status=PaymentStatus.CANCELED)
    service, session, subscriptions = make_service(payment)

    assert await service.handle_event(PaymentEvent("pay_1", PaymentStatus.CANCELED)) is None

    assert payment.status == PaymentStatus.CANCELED
    subscriptions.activate_plan.assert_not_awaited()
    session.commit.assert_not_awaited()


async def test_unknown_payment_is_ignored():
    service, session, subscriptions = make_service(None)

    assert await service.handle_event(paid_event()) is None
    subscriptions.activate_plan.assert_not_awaited()
    session.commit.assert_not_awaited()


@pytest.mark.parametrize("status", [PaymentStatus.SUCCEEDED, PaymentStatus.CANCELED])
async def test_final_payments_are_not_touched(status):
    payment = pending(status=status)
    service, session, _ = make_service(payment)

    assert await service.handle_event(PaymentEvent("pay_1", PaymentStatus.CANCELED)) is None
    assert payment.status == status
    session.commit.assert_not_awaited()
