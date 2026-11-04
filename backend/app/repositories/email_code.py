"""Репозиторий входа по почте: коды и журнал попыток для лимитов."""

from datetime import datetime

from sqlalchemy import delete, select, text, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.email_code import EmailAuthEvent, EmailLoginCode


class EmailCodeRepository:
    """Операции над кодами входа и событиями лимитов.

    Репозиторий делает только `flush`, а `commit` остаётся за сервисом.
    """

    def __init__(self, session: AsyncSession) -> None:
        """Сохраняет сессию БД.

        Args:
            session: Сессия текущего запроса.
        """
        self.session = session

    async def lock_email(self, email: str) -> None:
        """Берёт блокировку на адрес до конца транзакции.

        Запросы по одному адресу выстраиваются в очередь: без этого два параллельных запроса
        оба прошли бы проверку лимита, а счётчик попыток потерял бы одно из обновлений.

        Args:
            email: Нормализованный адрес.
        """
        await self.session.execute(
            text("SELECT pg_advisory_xact_lock(hashtext(:key))"), {"key": f"email-auth:{email}"}
        )

    async def event_times(
        self, kind: str, *, email: str | None = None, ip: str | None = None, since: datetime
    ) -> list[datetime]:
        """Возвращает моменты событий за период по адресу или IP, от старых к новым.

        Args:
            kind: «request» или «verify».
            email: Адрес для отбора; None — не отбирать по адресу.
            ip: IP для отбора; None — не отбирать по IP.
            since: Начало периода.

        Returns:
            Время событий по возрастанию.
        """
        query = select(EmailAuthEvent.created_at).where(
            EmailAuthEvent.kind == kind, EmailAuthEvent.created_at >= since
        )
        if email is not None:
            query = query.where(EmailAuthEvent.email == email)
        if ip is not None:
            query = query.where(EmailAuthEvent.ip == ip)
        rows = await self.session.scalars(query.order_by(EmailAuthEvent.created_at))
        return list(rows)

    async def add_event(self, kind: str, email: str, ip: str) -> None:
        """Записывает событие для подсчёта лимитов.

        Args:
            kind: «request» или «verify».
            email: Нормализованный адрес.
            ip: IP клиента.
        """
        self.session.add(EmailAuthEvent(kind=kind, email=email, ip=ip))
        await self.session.flush()

    async def invalidate_codes(self, email: str, at: datetime) -> None:
        """Гасит все действующие коды адреса: новый запрос заменяет прежние.

        Args:
            email: Нормализованный адрес.
            at: Момент погашения.
        """
        await self.session.execute(
            update(EmailLoginCode)
            .where(EmailLoginCode.email == email, EmailLoginCode.consumed_at.is_(None))
            .values(consumed_at=at)
        )

    async def create_code(self, email: str, code_hash: str, expires_at: datetime) -> EmailLoginCode:
        """Создаёт запись о коде.

        Args:
            email: Нормализованный адрес.
            code_hash: HMAC-хеш кода.
            expires_at: Когда код перестаёт действовать.

        Returns:
            Новая запись.
        """
        code = EmailLoginCode(email=email, code_hash=code_hash, expires_at=expires_at)
        self.session.add(code)
        await self.session.flush()
        return code

    async def get_active_code(self, email: str, now: datetime) -> EmailLoginCode | None:
        """Возвращает последний действующий код адреса.

        Args:
            email: Нормализованный адрес.
            now: Текущий момент: просроченные коды не возвращаются.

        Returns:
            Запись или None, если действующего кода нет.
        """
        return await self.session.scalar(
            select(EmailLoginCode)
            .where(
                EmailLoginCode.email == email,
                EmailLoginCode.consumed_at.is_(None),
                EmailLoginCode.expires_at > now,
            )
            .order_by(EmailLoginCode.id.desc())
            .limit(1)
        )

    async def add_attempt(self, code: EmailLoginCode, consume_at: datetime | None) -> None:
        """Засчитывает неверную попытку; при `consume_at` ещё и гасит код.

        Args:
            code: Код, который вводили.
            consume_at: Момент погашения (когда попытки закончились) или None.
        """
        code.attempts += 1
        if consume_at is not None:
            code.consumed_at = consume_at
        await self.session.flush()

    async def consume(self, code: EmailLoginCode, at: datetime) -> None:
        """Помечает код использованным.

        Args:
            code: Принятый код.
            at: Момент использования.
        """
        code.consumed_at = at
        await self.session.flush()

    async def purge_before(self, before: datetime) -> None:
        """Удаляет события и коды старше указанного момента.

        Args:
            before: Граница: всё, что создано раньше, удаляется.
        """
        await self.session.execute(delete(EmailAuthEvent).where(EmailAuthEvent.created_at < before))
        await self.session.execute(delete(EmailLoginCode).where(EmailLoginCode.created_at < before))
