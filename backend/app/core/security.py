"""Криптографические примитивы: JWT access-токены, refresh-токены и коды входа по почте."""

import hashlib
import hmac
import secrets
from datetime import UTC, datetime, timedelta

import jwt

from app.core.config import settings
from app.core.exceptions import InvalidToken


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


def generate_email_code() -> str:
    """Генерирует 6-значный код входа (с ведущими нулями) криптостойким генератором."""
    return f"{secrets.randbelow(10**6):06d}"


def hash_email_code(email: str, code: str) -> str:
    """Возвращает HMAC-SHA256 кода входа для хранения в БД.

    Кодов всего 10⁶, поэтому простой хеш подбирается мгновенно. HMAC с серверным ключом
    (`email_code_secret`, а если он не задан — производным от `jwt_secret`)
    делает утёкшую таблицу бесполезной без этого ключа.
    Адрес входит в данные, чтобы один и тот же код у разных адресов давал разные хеши.

    Args:
        email: Нормализованный адрес.
        code: Код из письма.

    Returns:
        Hex-строка хеша (64 символа).
    """
    secret = settings.email_code_secret or settings.jwt_secret
    key = hashlib.sha256(f"email-code:{secret}".encode()).digest()
    return hmac.new(key, f"{email}:{code}".encode(), hashlib.sha256).hexdigest()


def codes_equal(expected_hash: str, actual_hash: str) -> bool:
    """Сравнивает два хеша кода за постоянное время."""
    return hmac.compare_digest(expected_hash.encode(), actual_hash.encode())
