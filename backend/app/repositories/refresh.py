"""Репозиторий refresh-токенов: доступ к таблице `refresh_tokens`."""

import datetime

from sqlalchemy import select

from app.models.refresh_token import Refresh


class RefreshTokenRepository:
    """Операции над refresh-токенами.

    Репозиторий только делает `flush`, но не `commit`: границу транзакции
    определяет сервис, чтобы несколько операций фиксировались атомарно.
    """

    def __init__(self, session) -> None:
        """Сохраняет сессию БД.

        Args:
            session: Сессия текущего запроса.
        """
        self.session = session

    async def create(self, user_id: int, token_hash: str, expires_at: datetime.datetime) -> Refresh:
        """Добавляет в сессию новый refresh-токен.

        Args:
            user_id: Владелец токена.
            token_hash: SHA-256 хеш токена, не сам токен.
            expires_at: Момент истечения срока.

        Returns:
            Созданная запись.
        """
        token = Refresh(user_id=user_id, token_hash=token_hash, expires_at=expires_at)

        self.session.add(token)
        await self.session.flush()
        return token

    async def get_by_hash(self, token_hash: str) -> Refresh | None:
        """Находит токен по хешу.

        Args:
            token_hash: SHA-256 хеш предъявленного токена.

        Returns:
            Запись или None, если токен неизвестен.
        """
        return await self.session.scalar(select(Refresh).where(Refresh.token_hash == token_hash))

    async def revoke(self, token: Refresh) -> None:
        """Помечает токен отозванным текущим моментом (UTC).

        Запись остаётся в БД, чтобы повторное использование отозванного токена
        можно было отличить от неизвестного.

        Args:
            token: Токен, который нужно отозвать.
        """
        token.revoked_at = datetime.datetime.now(datetime.UTC)
        await self.session.flush()
