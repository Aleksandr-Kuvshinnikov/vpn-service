"""Бонус за подписку на канал: выдача, повтор, не подписан, двойное нажатие, кнопка в меню."""

import asyncio
import os
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from aiogram.enums import ChatMemberStatus
from aiogram.exceptions import TelegramBadRequest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ.setdefault("BOT_TOKEN", "1:test")
os.environ.setdefault("API_URL", "http://backend/api/v1")
os.environ.setdefault("INTERNAL_API_TOKEN", "x")
os.environ.setdefault("SUPPORT_CONTACT", "@support")

from tg_bot import handlers
from tg_bot.backend.exceptions import ChannelBonusAlreadyGranted
from tg_bot.backend.schemas import Subscription, TelegramUser


def sub(days_left: int = 15) -> Subscription:
    return Subscription.model_validate(
        {
            "status": "ACTIVE",
            "expire_at": (datetime.now(UTC) + timedelta(days=days_left)).isoformat(),
            "days_left": days_left,
            "subscription_url": "https://sub.example/x",
            "plan_title": "Пробный период",
            "devices_used": 0,
            "device_limit": 3,
        }
    )


def make_callback(data: str = "bonus:check") -> SimpleNamespace:
    return SimpleNamespace(
        data=data,
        from_user=SimpleNamespace(id=555, username="alex", full_name="Alex"),
        answer=AsyncMock(),
        message=SimpleNamespace(edit_text=AsyncMock(), answer=AsyncMock()),
    )


def make_bot(status: str = ChatMemberStatus.MEMBER, is_member: bool | None = None):
    member = SimpleNamespace(status=status)
    if is_member is not None:
        member.is_member = is_member
    return SimpleNamespace(get_chat_member=AsyncMock(return_value=member))


@pytest.fixture
def rendered(monkeypatch):
    shown: list[tuple[str, str, object]] = []

    async def fake_render(callback, screen, text, markup):
        shown.append((screen, text, markup))
        return True

    monkeypatch.setattr(handlers, "render", fake_render)
    monkeypatch.setattr(handlers, "render_error", AsyncMock())
    monkeypatch.setattr(handlers.settings, "bonus_channel", "@climb_channel")
    return shown


async def test_subscribed_user_gets_bonus(rendered):
    backend = SimpleNamespace(channel_bonus=AsyncMock(return_value=sub(15)))
    callback = make_callback()

    await handlers.on_bonus_check(callback, backend, make_bot())

    backend.channel_bonus.assert_awaited_once_with(555)
    screen, text, markup = rendered[0]
    assert screen == "bonus" and "Готово, +5 дней" in text
    assert markup.inline_keyboard[0][0].text == "🔑 Мой ключ"
    callback.answer.assert_awaited_once_with("Готово, +5 дней 🎉")


async def test_not_subscribed_user_sees_hint(rendered):
    backend = SimpleNamespace(channel_bonus=AsyncMock())
    callback = make_callback()

    await handlers.on_bonus_check(callback, backend, make_bot(ChatMemberStatus.LEFT))

    backend.channel_bonus.assert_not_awaited()
    screen, text, markup = rendered[0]
    assert "Сначала подпишитесь на канал" in text
    assert [b.text for row in markup.inline_keyboard for b in row] == [
        "Открыть канал",
        "Проверить подписку",
        "‹ Назад",
    ]
    callback.answer.assert_awaited_once_with("Сначала подпишитесь на канал")


async def test_restricted_member_counts_by_is_member(rendered):
    backend = SimpleNamespace(channel_bonus=AsyncMock(return_value=sub()))

    await handlers.on_bonus_check(
        make_callback(), backend, make_bot(ChatMemberStatus.RESTRICTED, is_member=True)
    )
    backend.channel_bonus.assert_awaited_once()

    backend.channel_bonus.reset_mock()
    await handlers.on_bonus_check(
        make_callback(), backend, make_bot(ChatMemberStatus.RESTRICTED, is_member=False)
    )
    backend.channel_bonus.assert_not_awaited()


async def test_second_time_shows_already_granted(rendered):
    backend = SimpleNamespace(channel_bonus=AsyncMock(side_effect=ChannelBonusAlreadyGranted("x")))
    callback = make_callback()

    await handlers.on_bonus_check(callback, backend, make_bot())

    assert "уже получили" in rendered[0][1]
    callback.answer.assert_awaited_once_with("")


async def test_double_click_grants_once(rendered):
    """Два нажатия подряд: бэкенд (под блокировкой строки) выдаёт бонус один раз, второе
    нажатие получает 409 и видит «уже получили» — без второй выдачи и без ошибки."""
    backend = SimpleNamespace(
        channel_bonus=AsyncMock(side_effect=[sub(15), ChannelBonusAlreadyGranted("x")])
    )
    bot = make_bot()

    await asyncio.gather(
        handlers.on_bonus_check(make_callback(), backend, bot),
        handlers.on_bonus_check(make_callback(), backend, bot),
    )

    assert backend.channel_bonus.await_count == 2
    texts_shown = [text for _, text, _ in rendered]
    assert sum("Готово" in t for t in texts_shown) == 1
    assert sum("уже получили" in t for t in texts_shown) == 1
    handlers.render_error.assert_not_awaited()


async def test_channel_api_failure_shows_error(rendered):
    bot = SimpleNamespace(
        get_chat_member=AsyncMock(
            side_effect=TelegramBadRequest(method=None, message="chat not found")
        )
    )
    backend = SimpleNamespace(channel_bonus=AsyncMock())

    await handlers.on_bonus_check(make_callback(), backend, bot)

    backend.channel_bonus.assert_not_awaited()
    handlers.render_error.assert_awaited_once()


async def test_bonus_screen_without_channel_is_unavailable(rendered, monkeypatch):
    monkeypatch.setattr(handlers.settings, "bonus_channel", "")

    await handlers.on_bonus(make_callback("bonus"))

    assert "пока недоступен" in rendered[0][1]


async def test_menu_shows_bonus_button_only_until_granted(rendered):
    def backend_for(available: bool):
        return SimpleNamespace(
            register=AsyncMock(
                return_value=TelegramUser(
                    id=1,
                    telegram_id=555,
                    trial_available=False,
                    has_remnawave_account=True,
                    channel_bonus_available=available,
                )
            ),
            get_subscription=AsyncMock(return_value=sub()),
        )

    user = SimpleNamespace(id=555, username="alex", full_name="Alex")
    await handlers.show_menu(make_callback("menu"), backend_for(True), user)
    await handlers.show_menu(make_callback("menu"), backend_for(False), user)

    with_bonus = [b.text for row in rendered[0][2].inline_keyboard for b in row]
    without = [b.text for row in rendered[1][2].inline_keyboard for b in row]
    assert "🎁 +5 дней за подписку" in with_bonus
    assert "🎁 +5 дней за подписку" not in without
    assert with_bonus[0] == "🔑 Мой ключ"


def test_admin_ids_parsing(monkeypatch):
    monkeypatch.setattr(handlers.settings, "admin_ids", "980017644, 42,x")
    assert handlers.settings.admin_id_set == {980017644, 42}
    monkeypatch.setattr(handlers.settings, "bonus_channel", "@climb")
    assert handlers.settings.bonus_channel_url == "https://t.me/climb"
