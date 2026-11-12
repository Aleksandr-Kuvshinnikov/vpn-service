"""Тексты экранов: предупреждения только когда актуальны, формат дат, длина подписи."""

import os
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ.setdefault("BOT_TOKEN", "1:test")
os.environ.setdefault("API_URL", "http://backend/api/v1")
os.environ.setdefault("INTERNAL_API_TOKEN", "x")
os.environ.setdefault("SUPPORT_CONTACT", "@support")

from tg_bot import texts
from tg_bot.backend.schemas import Plan, Stats, Subscription
from tg_bot.keyboards import key_menu, subscription_menu


def make(
    used: int = 1, limit: int = 3, days_left: int = 10, status: str = "ACTIVE"
) -> Subscription:
    return Subscription.model_validate(
        {
            "status": status,
            "expire_at": (datetime.now(UTC) + timedelta(days=days_left)).isoformat(),
            "days_left": days_left,
            "subscription_url": "https://sub.example/x",
            "plan_title": "1 месяц",
            "devices_used": used,
            "device_limit": limit,
        }
    )


def test_days_word():
    assert texts.days_word(1) == "1 день"
    assert texts.days_word(2) == "2 дня"
    assert texts.days_word(5) == "5 дней"
    assert texts.days_word(11) == "11 дней"
    assert texts.days_word(21) == "21 день"


def test_format_date_hides_current_year_only():
    now = datetime.now(UTC)
    assert texts.format_date(now) == now.strftime("%d.%m")
    other = now.replace(year=now.year + 1)
    assert texts.format_date(other) == other.strftime("%d.%m.%Y")


def test_subscription_without_warnings():
    text = texts.subscription_text(1, make())
    assert "⚠️" not in text
    assert "Устройства: 1 из 3." in text
    assert "<code>1</code>" in text
    assert texts.warning_action(make()) is None


def test_devices_full_warning_and_action():
    sub = make(used=3, limit=3)
    assert "Все 3 места заняты" in texts.subscription_text(1, sub)
    assert "Все 3 места заняты" in texts.key_text(sub)
    assert texts.warning_action(sub) == "free_slot"
    first = subscription_menu("free_slot").inline_keyboard[0][0]
    assert first.text == texts.BTN_FREE_SLOT and first.style == "primary"
    key_rows = key_menu(sub.subscription_url, "free_slot").inline_keyboard
    assert key_rows[1][0].text == texts.BTN_FREE_SLOT


def test_expires_soon_warning():
    sub = make(days_left=2)
    assert "закончится через 2 дня" in texts.subscription_text(1, sub)
    assert texts.warning_action(sub) == "renew"


def test_expired_subscription_has_status_line_and_renew():
    sub = make(days_left=0, status="EXPIRED")
    text = texts.subscription_text(1, sub)
    assert text.count("Закончилась") == 1 and "⚠️" not in text
    assert "ключ не заработает" in texts.key_text(sub)
    assert texts.warning_action(sub) == "renew"


def test_menu_text_by_state():
    assert "Подписка активна до" in texts.menu_text(make(), False)
    assert "Подписка закончилась" in texts.menu_text(make(days_left=0, status="EXPIRED"), False)
    assert "Попробуйте бесплатно" in texts.menu_text(None, True)
    assert texts.menu_text(None, False).endswith("Подписки пока нет.")


def test_key_text_has_code_block_and_escapes():
    sub = make()
    sub.subscription_url = "https://sub.example/<x>"
    assert "<code>https://sub.example/&lt;x&gt;</code>" in texts.key_text(sub)


def test_all_screens_fit_photo_caption():
    plans = [Plan(code="1m", title="1 месяц", days=30, price_rub=120)] * 4
    stats = Stats(
        users=1, bot_users=1, app_users=0, trials=1, channel_bonuses=0, with_panel_account=1
    )
    screens = [
        texts.start_text("Имя"),
        texts.menu_text(make(), False),
        texts.no_subscription_text(True),
        texts.trial_text(make()),
        texts.plans_text("https://offer"),
        texts.plans_soon_text(plans, "https://offer"),
        texts.method_text("12 месяцев", 1990),
        texts.pay_text("12 месяцев", 1990),
        texts.subscription_text(980017644, make(3, 3)),
        texts.key_text(make(3, 3)),
        texts.HOWTO_TEXT,
        *[texts.howto_platform_text(p) for p in texts.HOWTO_PLATFORMS],
        texts.devices_text(make(3, 3)),
        texts.support_text("@support", 980017644),
        texts.DOCS_TEXT,
        texts.ERROR_TEXT,
        texts.bonus_text("@climb", not_subscribed=True),
        texts.bonus_done_text(make()),
        texts.stats_text(stats),
    ]
    for text in screens:
        assert len(text) <= texts.CAPTION_MAX_LEN, text[:60]
        assert text.split(" ", 1)[1].startswith("<b>"), text[:60]


def test_support_text_escapes_contact():
    assert "&lt;b&gt;" in texts.support_text("<b>", 1)
