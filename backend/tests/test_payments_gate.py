"""Тесты ограничения оплаты списком `payments_only_for`: настройка, /plans и создание платежа."""

from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.api import deps
from app.core.config import Settings, settings
from app.main import app

TESTER = 111
OTHER = 222
HEADERS = {"X-Service-Token": "test-internal"}


@pytest.fixture
def gate(monkeypatch):
    """Включает оплату и ограничивает её одним пользователем."""
    monkeypatch.setattr(settings, "payments_enabled", True)
    monkeypatch.setattr(settings, "payments_only_for", str(TESTER))


def configure(monkeypatch, enabled: bool, only_for: str) -> None:
    monkeypatch.setattr(settings, "payments_enabled", enabled)
    monkeypatch.setattr(settings, "payments_only_for", only_for)


@pytest.mark.parametrize(
    ("enabled", "only_for", "telegram_id", "expected"),
    [
        (False, "", TESTER, False),
        (False, str(TESTER), TESTER, False),
        (True, "", TESTER, True),
        (True, "", None, True),
        (True, str(TESTER), TESTER, True),
        (True, str(TESTER), OTHER, False),
        (True, str(TESTER), None, False),
        (True, f" {TESTER} , {OTHER} ", OTHER, True),
        (True, f"{TESTER},", TESTER, True),
    ],
)
def test_payments_allowed_for(monkeypatch, enabled, only_for, telegram_id, expected):
    configure(monkeypatch, enabled, only_for)

    assert settings.payments_allowed_for(telegram_id) is expected


def test_empty_list_means_no_restriction(monkeypatch):
    configure(monkeypatch, True, "")

    assert settings.payments_only_for_ids == frozenset()


@pytest.mark.parametrize("bad", ["abc", "123,abc", "12.5"])
def test_invalid_list_fails_at_startup(bad):
    with pytest.raises(ValidationError):
        Settings(payments_only_for=bad)


def test_valid_list_is_accepted():
    assert Settings(payments_only_for="1, 2").payments_only_for_ids == {1, 2}


def get_plans(tg_id: int | None):
    params = {} if tg_id is None else {"tg_id": tg_id}
    return TestClient(app).get("/api/v1/internal/telegram/plans", params=params, headers=HEADERS)


def test_plans_show_payments_to_the_tester_only(gate):
    assert get_plans(TESTER).json()["payments_enabled"] is True
    assert get_plans(OTHER).json()["payments_enabled"] is False
    assert get_plans(None).json()["payments_enabled"] is False


def test_plans_without_list_behave_as_before(monkeypatch):
    configure(monkeypatch, True, "")

    assert get_plans(OTHER).json()["payments_enabled"] is True
    assert get_plans(None).json()["payments_enabled"] is True


def test_plans_with_payments_disabled_hide_payments_from_everyone(monkeypatch):
    configure(monkeypatch, False, str(TESTER))

    assert get_plans(TESTER).json()["payments_enabled"] is False


@pytest.fixture
def payment_service():
    """Сервис платежей и пользователь-заглушки: до БД и платёжки дело не доходит."""
    service = SimpleNamespace(create_payment=AsyncMock(return_value="https://pay.example/x"))
    app.dependency_overrides[deps.get_payment_service] = lambda: service
    app.dependency_overrides[deps.get_telegram_user] = lambda tg_id: SimpleNamespace(id=1)
    yield service
    app.dependency_overrides.clear()


def create_payment(tg_id: int):
    return TestClient(app).post(
        f"/api/v1/internal/telegram/{tg_id}/payments", json={"plan": "1m"}, headers=HEADERS
    )


def test_tester_can_create_a_payment(gate, payment_service):
    resp = create_payment(TESTER)

    assert resp.status_code == 201
    payment_service.create_payment.assert_awaited_once()


def test_other_user_gets_503_and_no_payment(gate, payment_service):
    resp = create_payment(OTHER)

    assert resp.status_code == 503
    payment_service.create_payment.assert_not_awaited()


def test_everyone_gets_503_when_payments_are_disabled(monkeypatch, payment_service):
    configure(monkeypatch, False, "")

    assert create_payment(TESTER).status_code == 503
    payment_service.create_payment.assert_not_awaited()
