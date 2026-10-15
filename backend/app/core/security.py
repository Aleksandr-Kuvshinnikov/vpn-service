"""Криптографические примитивы: пароли, JWT access-токены и refresh-токены."""

import hashlib
import secrets
from datetime import UTC, datetime, timedelta

import jwt
from pwdlib import PasswordHash

from app.core.config import settings
from app.core.exceptions import InvalidToken

password_hasher = PasswordHash.recommended()


def hash_password(password: str) -> str:
    """Возвращает хеш пароля с солью (алгоритм — рекомендованный pwdlib)."""
    return password_hasher.hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    """Проверяет пароль по сохранённому хешу."""
    return password_hasher.verify(password, password_hash)


def create_access_token(user_id: int) -> str:
    """Выпускает подписанный JWT access-токен.

    В поле `type` пишется `access`, чтобы токен нельзя было спутать с токенами
    другого назначения, подписанными тем же ключом.

    Args:
        user_id: ID пользователя; кладётся в `sub` строкой, как требует JWT.

    Returns:
        Закодированный JWT со сроком жизни `access_token_ttl_minutes`.
    """
    now = datetime.now(UTC)
    expire = now + timedelta(minutes=settings.access_token_ttl_minutes)
    payload = {"exp": expire, "sub": str(user_id), "iat": now, "type": "access"}

    return jwt.encode(payload, settings.jwt_secret, algorithm=settings.jwt_algorithm)


def decode_access_token(token: str) -> int:
    """Проверяет access-токен и возвращает ID пользователя.

    Алгоритм подписи передаётся явно списком, чтобы нельзя было подсунуть
    токен с другим алгоритмом.

    Args:
        token: Закодированный JWT.

    Returns:
        ID пользователя из поля `sub`.

    Raises:
        InvalidToken: Подпись неверна, токен просрочен или это не access-токен.
    """
    try:
        payload = jwt.decode(token, settings.jwt_secret, algorithms=[settings.jwt_algorithm])

    except jwt.PyJWTError:
        raise InvalidToken() from None

    if payload.get("type") != "access":
        raise InvalidToken()

    return int(payload["sub"])


def generate_refresh_token() -> str:
    """Генерирует случайный непрозрачный refresh-токен (32 байта энтропии)."""
    return secrets.token_urlsafe(32)


def hash_refresh_token(token: str) -> str:
    """Возвращает SHA-256 хеш refresh-токена для хранения в БД.

    В БД лежит только хеш, поэтому утечка таблицы не даёт готовых токенов.
    Быстрый SHA-256 достаточен, так как токен случайный и длинный, а не пароль.
    """
    return hashlib.sha256(token.encode()).hexdigest()
