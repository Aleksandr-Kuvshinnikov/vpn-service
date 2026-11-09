from datetime import UTC, datetime, timedelta

from tg_bot.backend.schemas import Subscription
from tg_bot.texts import key_text, subscription_text


def make(used: int, limit: int) -> Subscription:
    return Subscription.model_validate(
        {
            "status": "ACTIVE",
            "expire_at": (datetime.now(UTC) + timedelta(days=10)).isoformat(),
            "days_left": 10,
            "subscription_url": "https://sub.example/x",
            "plan_title": "Месяц",
            "devices_used": used,
            "device_limit": limit,
        }
    )


def test_full_limit_warns_in_key_and_subscription():
    sub = make(3, 3)
    assert "Все места под устройства заняты" in key_text(sub)
    assert "Все места под устройства заняты" in subscription_text(1, sub)


def test_free_slots_no_warning():
    sub = make(2, 3)
    assert "заняты" not in key_text(sub)
    assert "заняты" not in subscription_text(1, sub)
