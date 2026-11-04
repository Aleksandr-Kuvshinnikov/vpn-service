"""Репозиторий пользователей: доступ к таблице `users`."""

from datetime import datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.user import User


class UserRepository:
    """Операции над пользователями.

    Репозиторий делает только `flush` (чтобы получить `id` и поймать нарушения
    ограничений), а `commit` остаётся за сервисом, который управляет транзакцией.
    """

    def __init__(self, session: AsyncSession) -> None:
        """Сохраняет сессию БД.

        Args:
            session: Сессия текущего запроса.
        """
        self.session = session

    async def get_by_id(self, user_id: int) -> User | None:
        """Возвращает пользователя по ID или None."""
        return await self.session.get(User, user_id)

    async def get_by_email(self, email: str) -> User | None:
        """Возвращает пользователя по email или None.

        Сравнение точное, поэтому email нужно нормализовать до вызова.
        """
        return await self.session.scalar(select(User).where(User.email == email))

    async def create(self, email: str, password_hash: str) -> User:
        """Создаёт пользователя и делает flush, чтобы сразу получить его `id`.

        Raises:
            IntegrityError: Email уже занят (гонка между проверкой и вставкой).
        """
        user = User(email=email, password_hash=password_hash)
        self.session.add(user)
        await self.session.flush()
        return user

    async def attach_remnawave(self, user: User, remnawave_id: int) -> None:
        """Привязывает к пользователю его запись в Remnawave.

        Args:
            user: Пользователь.
            remnawave_id: ID пользователя в панели.
        """
        user.remnawave_id = remnawave_id
        await self.session.flush()

    async def mark_trial_used(self, user: User, at: datetime) -> None:
        """Фиксирует, что пользователь использовал пробный период.

        Args:
            user: Пользователь.
            at: Момент активации пробного периода.
        """
        user.trial_used_at = at
        await self.session.flush()

    async def get_by_telegram_id(self, telegram_id: int) -> User | None:
        return await self.session.scalar(select(User).where(User.telegram_id == telegram_id))

    async def create_from_telegram(self, telegram_id: int, username: str | None = None) -> User:
        """Создаёт пользователя, пришедшего из Telegram, без email и пароля.

        Args:
            telegram_id: ID пользователя в Telegram.
            username: Ник в Telegram без «@»; None, если ника нет.

        Raises:
            IntegrityError: telegram_id уже занят (гонка двух /start).
        """
        new_user = User(telegram_id=telegram_id, telegram_username=username)
        self.session.add(new_user)
        await self.session.flush()
        return new_user

    async def create_from_email(self, email: str) -> User:
        """Создаёт пользователя приложения: только почта, без пароля и Telegram.

        Args:
            email: Нормализованная почта.

        Returns:
            Новый пользователь с заполненным id.

        Raises:
            IntegrityError: Почта уже занята (гонка двух первых входов).
        """
        new_user = User(email=email)
        self.session.add(new_user)
        await self.session.flush()
        return new_user

    async def set_telegram_username(self, user: User, username: str | None) -> None:
        """Сохраняет новый ник пользователя в Telegram.

        Args:
            user: Пользователь.
            username: Ник без «@»; None, если пользователь его убрал.
        """
        user.telegram_username = username
        await self.session.flush()
