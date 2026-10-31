"""Сервис аутентификации: регистрация, вход, ротация и отзыв refresh-токенов."""

from datetime import UTC, datetime, timedelta
from enum import Enum

from pydantic import BaseModel
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.exceptions import InvalidCredentials, InvalidToken, UserAlreadyExists
from app.core.security import (
    create_access_token,
    generate_refresh_token,
    hash_password,
    hash_refresh_token,
    verify_password,
)
from app.models.user import User
from app.repositories.refresh import RefreshTokenRepository
from app.repositories.user import UserRepository


class Unset(Enum):
    """Маркер «значение не передавали», отличный от осмысленного None.

    Нужен там, где None значит «убрать» (например, пользователь удалил ник в Telegram),
    а «не знаю» должно оставить сохранённое значение нетронутым.
    """

    UNSET = "unset"


UNSET = Unset.UNSET

TELEGRAM_USERNAME_MAX = 32


def normalize_username(username: str | None) -> str | None:
    """Приводит ник из Telegram к виду, который храним: без «@», не длиннее поля в БД.

    Telegram ограничивает ник 32 символами, но лишний символ или пустая строка
    не должны ломать вход в бота, поэтому значение подрезается, а не отклоняется.

    Args:
        username: Ник как его прислал бот.

    Returns:
        Ник или None, если после очистки он пуст.
    """
    if username is None:
        return None
    cleaned = username.strip().lstrip("@")[:TELEGRAM_USERNAME_MAX]
    return cleaned or None


class TokenPair(BaseModel):
    """Пара токенов, выданная пользователю.

    Attributes:
        access_token: Короткоживущий JWT для заголовка Authorization.
        refresh_token: Исходное значение refresh-токена; в БД хранится только его хеш.
    """

    access_token: str
    refresh_token: str


class AuthService:
    """Бизнес-логика аутентификации.

    Сервис владеет транзакцией: репозитории делают только flush, а commit
    выполняется здесь, когда операция завершена целиком.
    """

    def __init__(self, session: AsyncSession) -> None:
        """Создаёт репозитории на переданной сессии.

        Args:
            session: Сессия БД текущего запроса.
        """
        self.session = session
        self.users_repo = UserRepository(session)
        self.refresh_tokens_repo = RefreshTokenRepository(session)

    async def register(self, email: str, password: str) -> TokenPair:
        """Регистрирует пользователя и сразу выдаёт ему токены.

        Email нормализуется (нижний регистр, без пробелов). Предварительная
        проверка даёт быстрый отказ, а обработка `IntegrityError` закрывает
        гонку двух одновременных регистраций с одним email.

        Args:
            email: Email пользователя.
            password: Пароль в открытом виде; сохраняется только его хеш.

        Returns:
            Пара токенов нового пользователя.

        Raises:
            UserAlreadyExists: Email уже занят.
        """
        fix_email = email.lower().strip()

        if await self.users_repo.get_by_email(fix_email):
            raise UserAlreadyExists()

        try:
            user_db = await self.users_repo.create(fix_email, password_hash=hash_password(password))

        except IntegrityError:
            await self.session.rollback()
            raise UserAlreadyExists() from None

        tokens = await self.issue_tokens(user_db)
        await self.session.commit()
        return tokens

    async def issue_tokens(self, user: User) -> TokenPair:
        """Выпускает access- и refresh-токены и сохраняет хеш refresh-токена.

        Коммит не делает: его выполняет вызывающий метод вместе со своей операцией.

        Args:
            user: Пользователь, для которого выпускаются токены.

        Returns:
            Пара токенов; refresh-токен возвращается в открытом виде единственный раз.
        """
        access = create_access_token(user_id=user.id)
        raw = generate_refresh_token()

        expires_at = datetime.now(UTC) + timedelta(days=settings.refresh_token_ttl_days)
        await self.refresh_tokens_repo.create(
            user_id=user.id, token_hash=hash_refresh_token(raw), expires_at=expires_at
        )

        return TokenPair(access_token=access, refresh_token=raw)

    async def login(self, email: str, password: str) -> TokenPair:
        """Проверяет учётные данные и выдаёт токены.

        Для несуществующего email, неверного пароля и деактивированного
        пользователя выбрасывается одно и то же исключение, чтобы не раскрывать,
        зарегистрирован ли email.

        Args:
            email: Email пользователя.
            password: Пароль в открытом виде.

        Returns:
            Пара токенов.

        Raises:
            InvalidCredentials: Неверный email или пароль, либо пользователь неактивен.
        """
        fix_email = email.lower().strip()

        db_user = await self.users_repo.get_by_email(email=fix_email)

        if (
            db_user is None
            or db_user.password_hash is None
            or not verify_password(password=password, password_hash=db_user.password_hash)
            or not db_user.is_active
        ):
            raise InvalidCredentials()

        tokens = await self.issue_tokens(db_user)
        await self.session.commit()
        return tokens

    async def refresh(self, raw: str | None) -> TokenPair:
        """Меняет refresh-токен на новую пару (ротация).

        Старый токен отзывается в той же транзакции, где выпускается новый, —
        повторно использовать его уже нельзя.

        Args:
            raw: Refresh-токен из cookie; None, если cookie не пришла.

        Returns:
            Новая пара токенов.

        Raises:
            InvalidToken: Токена нет, он неизвестен, отозван, просрочен или
                его владелец не найден/деактивирован.
        """
        if raw is None:
            raise InvalidToken()

        token = await self.refresh_tokens_repo.get_by_hash(hash_refresh_token(raw))

        if token is None:
            raise InvalidToken()

        if token.revoked_at is not None or token.expires_at <= datetime.now(UTC):
            raise InvalidToken()

        user = await self.users_repo.get_by_id(token.user_id)

        if user is None or not user.is_active:
            raise InvalidToken()

        await self.refresh_tokens_repo.revoke(token)

        tokens = await self.issue_tokens(user)
        await self.session.commit()

        return tokens

    async def logout(self, raw: str | None) -> None:
        """Отзывает refresh-токен.

        Идемпотентен: если токена нет, он неизвестен или уже отозван, метод
        просто ничего не делает, чтобы повторный выход не давал ошибку.

        Args:
            raw: Refresh-токен из cookie; None, если cookie не пришла.
        """
        if raw is None:
            return

        token = await self.refresh_tokens_repo.get_by_hash(token_hash=hash_refresh_token(raw))
        if token is None or token.revoked_at is not None:
            return
        await self.refresh_tokens_repo.revoke(token)
        await self.session.commit()

    async def get_or_create_by_telegram(
        self, telegram_id: int, username: str | Unset | None = UNSET
    ) -> User:
        """Находит пользователя по Telegram ID или создаёт нового, держа ник актуальным.

        Вызывается при /start и перед каждым действием из бота (через get_telegram_user).
        Если два запроса одновременно создают одного пользователя, второй получает
        IntegrityError и возвращает уже созданную запись.

        Ник сохраняется только когда он известен вызывающему: `/users` всегда передаёт
        его (в том числе None, если пользователь ник убрал), а остальные эндпоинты бота
        ника не знают и передают `UNSET`, чтобы не затереть сохранённый. Если ник не
        изменился, в БД ничего не пишется.

        Args:
            telegram_id: ID пользователя в Telegram.
            username: Ник без «@»; None — ника нет; `UNSET` — ник вызывающему неизвестен.

        Returns:
            Найденный или созданный пользователь.
        """
        fix_username = None if isinstance(username, Unset) else normalize_username(username)

        db_user = await self.users_repo.get_by_telegram_id(telegram_id)
        if db_user is not None:
            if not isinstance(username, Unset) and db_user.telegram_username != fix_username:
                await self.users_repo.set_telegram_username(db_user, fix_username)
                await self.session.commit()
            return db_user

        try:
            new_user = await self.users_repo.create_from_telegram(telegram_id, fix_username)
            await self.session.commit()
            return new_user

        except IntegrityError:
            await self.session.rollback()
            return await self.users_repo.get_by_telegram_id(telegram_id)
