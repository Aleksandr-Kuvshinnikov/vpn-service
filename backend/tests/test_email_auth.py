"""Тесты входа по почте: коды, лимиты, попытки, нормализация, создание пользователя."""

import re
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from app.core.exceptions import EmailDeliveryUnavailable, InvalidCode, RateLimited
from app.core.security import hash_email_code
from app.integrations.email.exceptions import EmailError
from app.models import User
from app.models.email_code import EmailLoginCode
from app.services.auth import TokenPair
from app.services.email_auth import (
    MAX_ATTEMPTS,
    REQUEST_PER_EMAIL_HOUR,
    REQUEST_PER_IP_HOUR,
    VERIFY_PER_IP_HOUR,
    EmailAuthService,
)

IP = "203.0.113.5"
EMAIL = "alex@example.com"


class FakeCodes:
    """Репозиторий кодов в памяти: время событий можно сдвигать, чтобы «подождать»."""

    def __init__(self) -> None:
        self.events: list[SimpleNamespace] = []
        self.codes: list[EmailLoginCode] = []

    def age(self, delta: timedelta) -> None:
        """Делает все события и коды старше на delta."""
        for event in self.events:
            event.created_at -= delta
        for code in self.codes:
            code.expires_at -= delta

    async def lock_email(self, email):
        pass

    async def event_times(self, kind, *, email=None, ip=None, since):
        return sorted(
            e.created_at
            for e in self.events
            if e.kind == kind
            and e.created_at >= since
            and (email is None or e.email == email)
            and (ip is None or e.ip == ip)
        )

    async def add_event(self, kind, email, ip):
        self.events.append(
            SimpleNamespace(kind=kind, email=email, ip=ip, created_at=datetime.now(UTC))
        )

    async def invalidate_codes(self, email, at):
        for code in self.codes:
            if code.email == email and code.consumed_at is None:
                code.consumed_at = at

    async def create_code(self, email, code_hash, expires_at):
        code = EmailLoginCode(
            id=len(self.codes) + 1,
            email=email,
            code_hash=code_hash,
            expires_at=expires_at,
            attempts=0,
            consumed_at=None,
        )
        self.codes.append(code)
        return code

    async def get_active_code(self, email, now):
        live = [
            c
            for c in self.codes
            if c.email == email and c.consumed_at is None and c.expires_at > now
        ]
        return live[-1] if live else None

    async def add_attempt(self, code, consume_at):
        code.attempts += 1
        if consume_at is not None:
            code.consumed_at = consume_at

    async def consume(self, code, at):
        code.consumed_at = at

    async def purge_before(self, before):
        pass


class FakeAuth:
    """Заглушка AuthService: пользователь создаётся в памяти, токены фиксированные."""

    def __init__(self) -> None:
        self.users: dict[str, User] = {}
        self.created: list[str] = []

    async def get_or_create_by_email(self, email):
        if email not in self.users:
            self.users[email] = User(id=len(self.users) + 1, email=email, is_active=True)
            self.created.append(email)
        return self.users[email]

    async def issue_tokens(self, user):
        return TokenPair(access_token=f"access-{user.id}", refresh_token=f"refresh-{user.id}")


def make_service(sender=None):
    session = AsyncMock()
    sender = sender if sender is not None else AsyncMock()
    auth = FakeAuth()
    service = EmailAuthService(session, sender, auth)
    codes = FakeCodes()
    service.codes = codes
    return service, codes, sender, auth, session


def sent_code(sender) -> str:
    """Достаёт шестизначный код из последнего отправленного письма."""
    text = sender.send.await_args.args[2]
    return re.search(r"\b(\d{6})\b", text).group(1)


async def test_request_sends_neutral_letter_with_code():
    service, _, sender, _, session = make_service()

    await service.request_code(EMAIL, IP)

    to, subject, text = sender.send.await_args.args
    html = sender.send.await_args.kwargs["html"]
    code = sent_code(sender)
    assert to == EMAIL
    assert subject == f"{code} — код для входа в Climb"
    assert re.fullmatch(r"\d{6}", code)
    assert "Действует 10 минут" in text
    assert code in html and "Действует 10 минут" in html
    session.commit.assert_awaited()


async def test_request_normalizes_email():
    service, codes, sender, _, _ = make_service()

    await service.request_code("  Alex@Example.COM ", IP)

    assert sender.send.await_args.args[0] == EMAIL
    assert codes.codes[0].email == EMAIL


async def test_code_is_stored_only_as_hash():
    service, codes, sender, _, _ = make_service()

    await service.request_code(EMAIL, IP)

    code = sent_code(sender)
    assert code not in codes.codes[0].code_hash
    assert codes.codes[0].code_hash == hash_email_code(EMAIL, code)


async def test_request_without_sender_is_unavailable():
    service, _, _, _, _ = make_service()
    service.sender = None

    with pytest.raises(EmailDeliveryUnavailable):
        await service.request_code(EMAIL, IP)


async def test_failed_send_rolls_back_and_keeps_limit_free():
    sender = AsyncMock()
    sender.send.side_effect = EmailError("smtp down")
    service, _, _, _, session = make_service(sender)

    with pytest.raises(EmailDeliveryUnavailable):
        await service.request_code(EMAIL, IP)

    session.rollback.assert_awaited_once()
    session.commit.assert_not_awaited()


async def test_slow_send_times_out_as_unavailable(monkeypatch):
    import asyncio

    from app.services import email_auth

    async def slow(*args, **kwargs):
        await asyncio.sleep(5)

    monkeypatch.setattr(email_auth, "SEND_DEADLINE", 0.05)
    sender = AsyncMock()
    sender.send.side_effect = slow
    service, _, _, _, session = make_service(sender)

    with pytest.raises(EmailDeliveryUnavailable):
        await service.request_code(EMAIL, IP)

    session.rollback.assert_awaited_once()
    session.commit.assert_not_awaited()


async def test_second_request_within_a_minute_is_limited():
    service, codes, _, _, _ = make_service()
    await service.request_code(EMAIL, IP)

    with pytest.raises(RateLimited) as info:
        await service.request_code(EMAIL, IP)

    assert 1 <= info.value.retry_after <= 61

    codes.age(timedelta(minutes=2))
    await service.request_code(EMAIL, IP)


async def test_email_hourly_limit():
    service, codes, _, _, _ = make_service()
    limit, _ = REQUEST_PER_EMAIL_HOUR
    for _ in range(limit):
        await service.request_code(EMAIL, IP)
        codes.age(timedelta(minutes=2))

    with pytest.raises(RateLimited) as info:
        await service.request_code(EMAIL, IP)

    assert info.value.retry_after > 60


async def test_ip_hourly_limit_across_different_emails():
    service, _, _, _, _ = make_service()
    limit, _ = REQUEST_PER_IP_HOUR
    for i in range(limit):
        await service.request_code(f"user{i}@example.com", IP)

    with pytest.raises(RateLimited):
        await service.request_code("another@example.com", IP)

    await service.request_code("another@example.com", "198.51.100.9")


async def test_new_code_replaces_previous():
    service, codes, sender, _, _ = make_service()
    await service.request_code(EMAIL, IP)
    old = sent_code(sender)
    codes.age(timedelta(minutes=2))
    await service.request_code(EMAIL, IP)
    new = sent_code(sender)

    if old != new:
        with pytest.raises(InvalidCode):
            await service.verify_code(EMAIL, old, IP)
    tokens = await service.verify_code(EMAIL, new, IP)

    assert tokens.access_token == "access-1"


async def test_verify_creates_user_for_new_email_and_reuses_for_known():
    service, codes, sender, auth, _ = make_service()
    await service.request_code(EMAIL, IP)
    await service.verify_code(EMAIL, sent_code(sender), IP)
    codes.age(timedelta(minutes=2))
    await service.request_code(EMAIL, IP)
    tokens = await service.verify_code(EMAIL, sent_code(sender), IP)

    assert auth.created == [EMAIL]
    assert tokens.refresh_token == "refresh-1"


async def test_code_is_single_use():
    service, _, sender, _, _ = make_service()
    await service.request_code(EMAIL, IP)
    code = sent_code(sender)

    await service.verify_code(EMAIL, code, IP)

    with pytest.raises(InvalidCode):
        await service.verify_code(EMAIL, code, IP)


async def test_wrong_code_counts_attempts_and_burns_the_code():
    service, codes, sender, _, session = make_service()
    await service.request_code(EMAIL, IP)
    real = sent_code(sender)
    wrong = "000000" if real != "000000" else "111111"

    for _ in range(MAX_ATTEMPTS):
        with pytest.raises(InvalidCode):
            await service.verify_code(EMAIL, wrong, IP)

    assert codes.codes[0].attempts == MAX_ATTEMPTS
    assert codes.codes[0].consumed_at is not None
    # Даже верный код после исчерпания попыток не принимается.
    with pytest.raises(InvalidCode):
        await service.verify_code(EMAIL, real, IP)
    session.commit.assert_awaited()


async def test_expired_code_is_rejected():
    service, codes, sender, _, _ = make_service()
    await service.request_code(EMAIL, IP)
    codes.age(timedelta(minutes=11))

    with pytest.raises(InvalidCode):
        await service.verify_code(EMAIL, sent_code(sender), IP)


async def test_verify_without_request_gives_same_error_as_wrong_code():
    service, _, _, _, _ = make_service()

    with pytest.raises(InvalidCode):
        await service.verify_code("never@example.com", "123456", IP)


async def test_blocked_user_gets_generic_error():
    service, _, sender, auth, _ = make_service()
    auth.users[EMAIL] = User(id=5, email=EMAIL, is_active=False)
    await service.request_code(EMAIL, IP)

    with pytest.raises(InvalidCode):
        await service.verify_code(EMAIL, sent_code(sender), IP)


async def test_verify_limit_per_ip():
    service, _, _, _, _ = make_service()
    limit, _ = VERIFY_PER_IP_HOUR
    for i in range(limit):
        with pytest.raises(InvalidCode):
            await service.verify_code(f"user{i}@example.com", "123456", IP)

    with pytest.raises(RateLimited) as info:
        await service.verify_code("last@example.com", "123456", IP)

    assert info.value.retry_after > 60
    with pytest.raises(InvalidCode):
        await service.verify_code("last@example.com", "123456", "198.51.100.9")
