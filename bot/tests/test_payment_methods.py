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
    """Подменяет отрисовку экрана и запоминает, что показано."""
    shown: list[tuple[str, object]] = []

    async def fake_render(callback, text, markup):
        shown.append((text, markup))

    monkeypatch.setattr(handlers, "render", fake_render)
    monkeypatch.setattr(handlers, "render_error", AsyncMock())
    return shown


def buttons(markup) -> list[tuple[str, str | None, str | None]]:
    return [
        (b.text, b.callback_data, b.url) for row in markup.inline_keyboard for b in row
    ]


def test_method_menu_has_sbp_first_then_card_then_back():
    menu = buttons(pay_method_menu("1m", ["sbp", "card"]))

    assert menu == [
        ("СБП", "paym:sbp:1m", None),
        ("Картой", "paym:card:1m", None),
        ("⬅️ Назад", "plans", None),
    ]


def test_callback_data_fits_telegram_limit():
    for code in ["1m", "3m", "6m", "12m"]:
        for _, data, _ in buttons(pay_method_menu(code, ["sbp", "card", "sberpay"])):
            assert len(data.encode()) <= 64


async def test_choosing_a_plan_offers_the_methods_without_creating_a_payment(rendered):
    backend = make_backend(catalog(["sbp", "card"]))

    await handlers.on_plan(make_callback("plan:1m"), backend)

    backend.create_payment.assert_not_awaited()
    text, markup = rendered[0]
    assert "Выберите способ оплаты" in text
    assert "добавляет комиссию ~6%" in text
    assert [b[0] for b in buttons(markup)] == ["СБП", "Картой", "⬅️ Назад"]


async def test_choosing_a_method_creates_the_payment_with_it(rendered):
    backend = make_backend(catalog(["sbp", "card"]))

    await handlers.on_pay_method(make_callback("paym:card:1m"), backend)

    backend.create_payment.assert_awaited_once_with(555, "1m", "card")
    assert buttons(rendered[0][1])[0] == ("Оплатить", None, "https://pay.example/x")


async def test_without_methods_the_payment_is_created_at_once(rendered):
    backend = make_backend(catalog([]))

    await handlers.on_plan(make_callback("plan:1m"), backend)

    backend.create_payment.assert_awaited_once_with(555, "1m", None)
    assert buttons(rendered[0][1])[0][2] == "https://pay.example/x"


async def test_stale_method_button_shows_the_current_list_instead_of_paying(rendered):
    backend = make_backend(catalog(["sbp", "card"]))

    await handlers.on_pay_method(make_callback("paym:bitcoin:1m"), backend)

    backend.create_payment.assert_not_awaited()
    assert "Выберите способ оплаты" in rendered[0][0]


async def test_method_button_after_payments_were_switched_off(rendered):
    backend = make_backend(catalog(["sbp"], enabled=False))

    await handlers.on_pay_method(make_callback("paym:sbp:1m"), backend)

    backend.create_payment.assert_not_awaited()


async def test_unknown_plan_in_method_button(rendered):
    backend = make_backend(catalog(["sbp", "card"]))

    await handlers.on_pay_method(make_callback("paym:sbp:99y"), backend)

    backend.create_payment.assert_not_awaited()
