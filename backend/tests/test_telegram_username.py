"""Тесты привязки пользователей к Telegram-нику: AuthService, схема и эндпоинт /users."""

from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.exc import IntegrityError

from app.api import deps
from app.main import app
from app.models import User
from app.schemas.telegram import TelegramUserCreate
from app.services.auth import UNSET, AuthService, normalize_username


class FakeUsers:
    """Репозиторий пользователей в памяти; считает записи, чтобы проверять «ничего не писали»."""

    def __init__(self, existing: User | None = None) -> None:
        self.user = existing
        self.created_with: list[tuple[int, str | None]] = []
        self.username_writes = 0

    async def get_by_telegram_id(self, telegram_id: int) -> User | None:
        return self.user

    async def create_from_telegram(self, telegram_id: int, username: str | None = None) -> User:
        self.created_with.append((telegram_id, username))
        self.user = User(id=1, telegram_id=telegram_id, telegram_username=username)
        return self.user

    async def set_telegram_username(self, user: User, username: str | None) -> None:
        self.username_writes += 1
        user.telegram_username = username


def make_service(users: FakeUsers) -> tuple[AuthService, AsyncMock]:
    session = AsyncMock()
    service = AuthService(session)
    service.users_repo = users
    return service, session


def existing(username: str | None) -> User:
    return User(id=1, telegram_id=555, telegram_username=username)


async def test_new_user_is_created_with_username():
    users = FakeUsers()
    service, session = make_service(users)

    user = await service.get_or_create_by_telegram(555, "alice")

    assert users.created_with == [(555, "alice")]
    assert user.telegram_username == "alice"
    session.commit.assert_awaited_once()


async def test_new_user_without_username():
    users = FakeUsers()
    service, _ = make_service(users)

    await service.get_or_create_by_telegram(555, None)

    assert users.created_with == [(555, None)]


async def test_changed_username_is_updated_and_committed():
    users = FakeUsers(existing("old"))
    service, session = make_service(users)

    user = await service.get_or_create_by_telegram(555, "new")

    assert user.telegram_username == "new"
    assert users.username_writes == 1
    session.commit.assert_awaited_once()


async def test_removed_username_is_cleared():
    users = FakeUsers(existing("old"))
    service, _ = make_service(users)

    user = await service.get_or_create_by_telegram(555, None)

    assert user.telegram_username is None
    assert users.username_writes == 1


async def test_same_username_writes_nothing():
    users = FakeUsers(existing("alice"))
    service, session = make_service(users)

    await service.get_or_create_by_telegram(555, "alice")

    assert users.username_writes == 0
    session.commit.assert_not_awaited()


async def test_unknown_username_keeps_the_stored_one():
    """Эндпоинты бота без ника (триал, оплата) не должны затирать сохранённый ник."""
    users = FakeUsers(existing("alice"))
    service, session = make_service(users)

    user = await service.get_or_create_by_telegram(555)

    assert user.telegram_username == "alice"
    assert users.username_writes == 0
    session.commit.assert_not_awaited()


async def test_unset_on_new_user_stores_no_username():
    users = FakeUsers()
    service, _ = make_service(users)

    await service.get_or_create_by_telegram(555, UNSET)

    assert users.created_with == [(555, None)]


async def test_race_on_create_returns_the_existing_user():
    class RacingUsers(FakeUsers):
        calls = 0

        async def get_by_telegram_id(self, telegram_id: int):
            self.calls += 1
            return None if self.calls == 1 else existing("alice")

        async def create_from_telegram(self, telegram_id, username=None):
            raise IntegrityError("insert", {}, Exception("duplicate"))

    service, session = make_service(RacingUsers())

    user = await service.get_or_create_by_telegram(555, "alice")

    assert user.telegram_username == "alice"
    session.rollback.assert_awaited_once()


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("alice", "alice"),
        ("@alice", "alice"),
        ("  alice ", "alice"),
        ("", None),
        ("@", None),
        (None, None),
        ("a" * 40, "a" * 32),
    ],
)
def test_normalize_username(raw, expected):
    assert normalize_username(raw) == expected


def test_create_schema_username_is_optional():
    assert TelegramUserCreate(telegram_id=1).username is None
    assert TelegramUserCreate(telegram_id=1, username="alice").username == "alice"


def test_users_endpoint_passes_username_to_the_service():
    service = SimpleNamespace(
        get_or_create_by_telegram=AsyncMock(
            return_value=SimpleNamespace(
                id=1,
                telegram_id=555,
                trial_used_at=None,
                remnawave_id=None,
                channel_bonus_at=None,
            )
        )
    )
    app.dependency_overrides[deps.get_auth_service] = lambda: service
    try:
        resp = TestClient(app).post(
            "/api/v1/internal/telegram/users",
            json={"telegram_id": 555, "username": "alice"},
            headers={"X-Service-Token": "test-internal"},
        )
    finally:
        app.dependency_overrides.clear()

    assert resp.status_code == 200
    service.get_or_create_by_telegram.assert_awaited_once_with(555, "alice")
