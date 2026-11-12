"""Выбор способа оплаты в боте: кнопки «СБП» / «Картой», запрос к бэкенду, устаревшие кнопки.

Запуск из каталога bot: `python -m pytest tests`. Telegram и бэкенд заменены заглушками.
"""

import os
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ.setdefault("BOT_TOKEN", "1:test")
os.environ.setdefault("API_URL", "http://backend/api/v1")
os.environ.setdefault("INTERNAL_API_TOKEN", "x")
os.environ.setdefault("SUPPORT_CONTACT", "@support")

from tg_bot import handlers
from tg_bot.backend.exceptions import BackendUnavailable
from tg_bot.backend.schemas import PaymentLink, Plan, PlanCatalog
from tg_bot.keyboards import pay_method_menu

PLAN = Plan(code="1m", title="1 месяц", days=30, price_rub=199)


def catalog(methods: list[str], enabled: bool = True) -> PlanCatalog:
    return PlanCatalog(payments_enabled=enabled, plans=[PLAN], payment_methods=methods)


def make_backend(cat: PlanCatalog) -> SimpleNamespace:
    return SimpleNamespace(
        get_plans=AsyncMock(return_value=cat),
        create_payment=AsyncMock(
            return_value=PaymentLink(confirmation_url="https://pay.example/x")
        ),
    )


def make_callback(data: str) -> SimpleNamespace:
    return SimpleNamespace(
        data=data,
        from_user=SimpleNamespace(id=555),
        answer=AsyncMock(),
        message=SimpleNamespace(edit_text=AsyncMock(), answer=AsyncMock()),
    )


@pytest.fixture
def rendered(monkeypatch):
    """Подменяет отрисовку экрана и запоминает, что показано: (экран, текст, клавиатура)."""
    shown: list[tuple[str, str, object]] = []

    async def fake_render(callback, screen, text, markup):
        shown.append((screen, text, markup))
        return True

    monkeypatch.setattr(handlers, "render", fake_render)
    monkeypatch.setattr(handlers, "render_error", AsyncMock())
    return shown


def buttons(markup) -> list[tuple[str, str | None, str | None]]:
    return [(b.text, b.callback_data, b.url) for row in markup.inline_keyboard for b in row]


def test_method_menu_has_sbp_first_then_card_then_back():
    menu = pay_method_menu("1m", ["sbp", "card"])

    assert buttons(menu) == [
        ("СБП", "paym:sbp:1m", None),
        ("Картой", "paym:card:1m", None),
        ("‹ Назад", "plans", None),
    ]
    rows = menu.inline_keyboard
    assert rows[0][0].style == "primary" and len(rows[0]) == 1
    assert rows[1][0].style is None


def test_method_menu_puts_secondary_methods_two_per_row():
    rows = pay_method_menu("1m", ["sbp", "card", "sberpay"]).inline_keyboard
    assert [len(r) for r in rows] == [1, 2, 1]


def test_callback_data_fits_telegram_limit():
    for code in ["1m", "3m", "6m", "12m"]:
        for _, data, _ in buttons(pay_method_menu(code, ["sbp", "card", "sberpay"])):
            assert len(data.encode()) <= 64


async def test_choosing_a_plan_offers_the_methods_without_creating_a_payment(rendered):
    backend = make_backend(catalog(["sbp", "card"]))

    await handlers.on_plan(make_callback("plan:1m"), backend)

    backend.create_payment.assert_not_awaited()
    screen, text, markup = rendered[0]
    assert screen == "method"
    assert "Выберите способ оплаты" in text
    assert "комиссию около 6%" in text
    assert [b[0] for b in buttons(markup)] == ["СБП", "Картой", "‹ Назад"]


async def test_choosing_a_method_creates_the_payment_with_it(rendered):
    backend = make_backend(catalog(["sbp", "card"]))

    await handlers.on_pay_method(make_callback("paym:card:1m"), backend)

    backend.create_payment.assert_awaited_once_with(555, "1m", "card")
    screen, text, markup = rendered[0]
    assert screen == "pay" and "1 месяц — 199 ₽" in text
    assert buttons(markup)[0] == ("Оплатить", None, "https://pay.example/x")
    assert markup.inline_keyboard[0][0].style == "success"
    assert buttons(markup)[1] == ("Не получилось оплатить?", "payfail:1m", None)


async def test_pay_failed_button_returns_to_methods(rendered):
    backend = make_backend(catalog(["sbp", "card"]))

    await handlers.on_pay_failed(make_callback("payfail:1m"), backend)

    backend.create_payment.assert_not_awaited()
    assert rendered[0][0] == "method"


async def test_without_methods_the_payment_is_created_at_once(rendered):
    backend = make_backend(catalog([]))

    await handlers.on_plan(make_callback("plan:1m"), backend)

    backend.create_payment.assert_awaited_once_with(555, "1m", None)
    assert rendered[0][0] == "pay"


async def test_stale_method_button_shows_the_current_list_instead_of_paying(rendered):
    backend = make_backend(catalog(["sbp"]))

    await handlers.on_pay_method(make_callback("paym:card:1m"), backend)

    backend.create_payment.assert_not_awaited()
    assert [b[0] for b in buttons(rendered[0][2])] == ["СБП", "‹ Назад"]


async def test_method_button_after_payments_were_switched_off(rendered):
    backend = make_backend(catalog(["sbp"], enabled=False))

    await handlers.on_pay_method(make_callback("paym:sbp:1m"), backend)

    backend.create_payment.assert_not_awaited()
    screen, text, _ = rendered[0]
    assert screen == "plans" and "Оплата скоро появится" in text


async def test_unknown_plan_in_method_button(rendered):
    backend = make_backend(catalog(["sbp"]))

    await handlers.on_pay_method(make_callback("paym:sbp:99m"), backend)

    backend.create_payment.assert_not_awaited()
    assert "Тариф не найден" in rendered[0][1]


async def test_backend_failure_shows_payment_failed_screen(rendered):
    backend = make_backend(catalog([]))
    backend.create_payment.side_effect = BackendUnavailable("down")

    await handlers.on_plan(make_callback("plan:1m"), backend)

    screen, text, markup = rendered[0]
    assert screen == "pay" and "Платёж не создан" in text
    assert [b[0] for b in buttons(markup)] == ["💳 Тарифы", "‹ Назад"]
