"""Тесты метки канала (tag BOT/APP) в панели: клиент, сервис и backfill-скрипт."""

import json
from unittest.mock import AsyncMock

import httpx
import pytest

from app.core.config import settings
from app.integrations.remnawave.client import RemnawaveClient
from app.integrations.remnawave.schemas import PanelTag, RemnawaveUser
from app.models import User
from app.services.subscription import SubscriptionService
from scripts.backfill_panel_tag import plan_tag_updates
from tests.test_panel_info import NOW, make_client, panel_response, rw_user


def make_service(rw: AsyncMock) -> SubscriptionService:
    service = SubscriptionService(AsyncMock(), rw, settings)
    service.users = AsyncMock()
    return service


def test_tag_values_are_valid_for_the_strictest_format():
    for tag in PanelTag:
        assert tag.isupper() and tag.isalnum() and len(tag) <= 16


@pytest.mark.parametrize(("telegram_id", "expected"), [(555, PanelTag.BOT), (None, PanelTag.APP)])
def test_panel_tag_by_channel(telegram_id, expected):
    user = User(id=1, telegram_id=telegram_id)

    assert SubscriptionService.panel_tag(user) == expected


async def test_create_user_sends_tag():
    seen: list[httpx.Request] = []
    await make_client(seen).create_user("user_1", NOW, ["squad"], tag="APP")

    assert json.loads(seen[0].content)["tag"] == "APP"


async def test_create_user_omits_tag_by_default():
    seen: list[httpx.Request] = []
    await make_client(seen).create_user("user_1", NOW, ["squad"])

    assert "tag" not in json.loads(seen[0].content)


async def test_update_info_sends_tag_only_when_given():
    seen: list[httpx.Request] = []
    client: RemnawaveClient = make_client(seen)
    await client.update_info(42, None, None, tag="BOT")
    await client.update_info(42, None, "id 1")

    assert json.loads(seen[0].content) == {"id": 42, "tag": "BOT"}
    assert "tag" not in json.loads(seen[1].content)


async def test_new_bot_user_is_created_with_bot_tag():
    rw = AsyncMock()
    rw.create_user.return_value = rw_user()
    user = User(id=7, telegram_id=555, telegram_username="alice", remnawave_id=None)

    await make_service(rw).grant_access(user, 30)

    assert rw.create_user.await_args.kwargs["tag"] == "BOT"


async def test_new_app_user_is_created_with_app_tag():
    rw = AsyncMock()
    rw.create_user.return_value = rw_user()
    user = User(id=8, telegram_id=None, email="a@b.test", remnawave_id=None)

    await make_service(rw).grant_access(user, 30)

    assert rw.create_user.await_args.kwargs["tag"] == "APP"


async def test_existing_user_without_tag_gets_it():
    rw = AsyncMock()
    rw.get_user.return_value = rw_user()
    user = User(id=8, telegram_id=None, email="a@b.test", remnawave_id=42)

    await make_service(rw).grant_access(user, 30)

    assert rw.update_info.await_args.kwargs["tag"] == "APP"


async def test_existing_manual_tag_is_not_overwritten():
    rw = AsyncMock()
    existing = rw_user()
    existing.tag = "VIP"
    rw.get_user.return_value = existing
    user = User(id=8, telegram_id=None, email="a@b.test", remnawave_id=42)

    await make_service(rw).grant_access(user, 30)

    assert rw.update_info.await_args.kwargs["tag"] is None


def test_remnawave_user_reads_tag():
    parsed = RemnawaveUser.model_validate(panel_response({"tag": "APP"})["response"])
    without = RemnawaveUser.model_validate(panel_response({})["response"])

    assert (parsed.tag, without.tag) == ("APP", None)


def test_backfill_plan_skips_users_that_already_have_a_tag():
    bot = User(id=1, telegram_id=555, remnawave_id=10)
    app = User(id=2, telegram_id=None, remnawave_id=11)
    manual = User(id=3, telegram_id=None, remnawave_id=12)
    done = User(id=4, telegram_id=555, remnawave_id=13)
    gone = User(id=5, telegram_id=None, remnawave_id=14)

    def panel(rid: int, tag: str | None) -> RemnawaveUser:
        u = rw_user()
        u.id, u.tag = rid, tag
        return u

    panel_users = {
        10: panel(10, None),
        11: panel(11, None),
        12: panel(12, "VIP"),
        13: panel(13, "BOT"),
    }

    plan = plan_tag_updates([bot, app, manual, done, gone], panel_users)

    assert [(u.id, tag) for u, _, tag in plan.todo] == [(1, "BOT"), (2, "APP")]
    assert plan.missing == 1
    assert plan.already == 2  # ручная метка и уже проставленная
