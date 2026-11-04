"""Вход по почте без пароля: код на адрес, лимиты, проверка кода и выдача токенов."""

import asyncio
import logging
from datetime import UTC, datetime, timedelta

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.email import normalize_email
from app.core.exceptions import EmailDeliveryUnavailable, InvalidCode, RateLimited
from app.core.security import codes_equal, generate_email_code, hash_email_code
from app.integrations.email.base import EmailSender
from app.integrations.email.exceptions import EmailError
from app.repositories.email_code import EmailCodeRepository
from app.services.auth import AuthService, TokenPair

logger = logging.getLogger(__name__)

CODE_TTL = timedelta(minutes=10)
MAX_ATTEMPTS = 5

# Лимиты: (сколько событий, окно). Запрос кода — на адрес и на IP, проверка — на IP.
REQUEST_PER_EMAIL_MINUTE = (1, timedelta(minutes=1))
REQUEST_PER_EMAIL_HOUR = (5, timedelta(hours=1))
REQUEST_PER_IP_HOUR = (10, timedelta(hours=1))
VERIFY_PER_IP_HOUR = (50, timedelta(hours=1))

# Письмо не должно задерживать ответ приложению дольше этого срока, секунды.
SEND_DEADLINE = 7.0

# События и коды старше этого срока удаляются при очередном запросе кода.
RETENTION = timedelta(days=1)

LETTER_SUBJECT = "Код для входа в Climb"
LETTER_TEXT = (
    "Код для входа в Climb: {code}. Действует 10 минут.\n"
    "Если вы не запрашивали код, просто проигнорируйте это письмо."
)


class EmailAuthService:
    """Вход по одноразовому коду из письма.

    Не раскрывает, есть ли у адреса аккаунт: запрос кода не обращается к пользователям,
    а все причины отказа при проверке дают одну и ту же ошибку. Лимиты считаются по журналу
    событий в БД. Сервис владеет транзакцией: коммитит сам, в том числе перед ошибкой
    (иначе журнал попыток и счётчик неверных кодов откатились бы вместе с запросом).
    """

    def __init__(
        self,
        session: AsyncSession,
        sender: EmailSender | None,
        auth: AuthService | None = None,
    ) -> None:
        """Собирает сервис из зависимостей.

        Args:
            session: Сессия текущего запроса.
            sender: Отправитель писем; None — отправка не настроена.
            auth: Сервис токенов и пользователей; по умолчанию создаётся на той же сессии.
        """
        self.session = session
        self.sender = sender
        self.codes = EmailCodeRepository(session)
        self.auth = auth or AuthService(session)

    @staticmethod
    def _retry_after(times: list[datetime], limit: int, window: timedelta, now: datetime) -> int:
        """Считает, через сколько секунд освободится место в окне лимита.

        Args:
            times: Моменты событий в окне по возрастанию (их не меньше `limit`).
            limit: Сколько событий допустимо в окне.
            window: Длина окна.
            now: Текущий момент.

        Returns:
            Секунды до освобождения, не меньше 1.
        """
        oldest_blocking = times[len(times) - limit]
        return max(1, int((oldest_blocking + window - now).total_seconds()) + 1)

    async def _check_limit(
        self,
        kind: str,
        rule: tuple[int, timedelta],
        now: datetime,
        *,
        email: str | None = None,
        ip: str | None = None,
    ) -> None:
        """Проверяет лимит и выбрасывает RateLimited, если он исчерпан.

        Args:
            kind: «request» или «verify».
            rule: Пара (сколько событий, окно).
            now: Текущий момент.
            email: Считать события по адресу.
            ip: Считать события по IP.

        Raises:
            RateLimited: Лимит исчерпан; в исключении — время ожидания.
        """
        limit, window = rule
        times = await self.codes.event_times(kind, email=email, ip=ip, since=now - window)
        if len(times) >= limit:
            await self.session.commit()
            raise RateLimited(self._retry_after(times, limit, window, now))

    async def request_code(self, email: str, ip: str) -> None:
        """Создаёт код входа и отправляет его на почту.

        Порядок: лимиты → новый код (прежние гасятся) → отправка → commit. Если письмо
        не ушло, всё откатывается: неудачная отправка не тратит лимит и не оставляет код.

        Args:
            email: Адрес как его ввёл пользователь (нормализуется здесь).
            ip: IP клиента.

        Raises:
            RateLimited: Слишком частые запросы с этого адреса или IP.
            EmailDeliveryUnavailable: Отправка не настроена или письмо не принято.
        """
        if self.sender is None:
            raise EmailDeliveryUnavailable()

        fix_email = normalize_email(email)
        now = datetime.now(UTC)

        await self.codes.lock_email(fix_email)
        await self._check_limit("request", REQUEST_PER_EMAIL_MINUTE, now, email=fix_email)
        await self._check_limit("request", REQUEST_PER_EMAIL_HOUR, now, email=fix_email)
        await self._check_limit("request", REQUEST_PER_IP_HOUR, now, ip=ip)

        code = generate_email_code()
        await self.codes.purge_before(now - RETENTION)
        await self.codes.invalidate_codes(fix_email, now)
        await self.codes.create_code(fix_email, hash_email_code(fix_email, code), now + CODE_TTL)
        await self.codes.add_event("request", fix_email, ip)

        try:
            await asyncio.wait_for(
                self.sender.send(fix_email, LETTER_SUBJECT, LETTER_TEXT.format(code=code)),
                timeout=SEND_DEADLINE,
            )
        except TimeoutError:
            await self.session.rollback()
            logger.error("Login code e-mail was not sent: timed out after %ss", SEND_DEADLINE)
            raise EmailDeliveryUnavailable() from None
        except EmailError as e:
            await self.session.rollback()
            logger.error("Login code e-mail was not sent: %s", e)
            raise EmailDeliveryUnavailable() from None

        await self.session.commit()

    async def verify_code(self, email: str, code: str, ip: str) -> TokenPair:
        """Проверяет код и выдаёт токены; новая почта становится новым пользователем.

        Неверный код засчитывается в `attempts`; на пятой ошибке код гасится. Принятый код
        гасится сразу и отдельным commit: токены выдаются уже после него, поэтому сбой
        на выдаче не позволит использовать код повторно.

        Args:
            email: Адрес (нормализуется здесь).
            code: Шестизначный код из письма.
            ip: IP клиента.

        Returns:
            Пара токенов.

        Raises:
            RateLimited: Слишком много попыток проверки с этого IP.
            InvalidCode: Код неверен, просрочен, исчерпан или не запрашивался,
                либо пользователь заблокирован.
        """
        fix_email = normalize_email(email)
        now = datetime.now(UTC)

        await self.codes.lock_email(fix_email)
        await self._check_limit("verify", VERIFY_PER_IP_HOUR, now, ip=ip)
        await self.codes.add_event("verify", fix_email, ip)

        row = await self.codes.get_active_code(fix_email, now)
        if row is None or row.attempts >= MAX_ATTEMPTS:
            await self.session.commit()
            raise InvalidCode()

        if not codes_equal(row.code_hash, hash_email_code(fix_email, code)):
            exhausted = row.attempts + 1 >= MAX_ATTEMPTS
            await self.codes.add_attempt(row, now if exhausted else None)
            await self.session.commit()
            raise InvalidCode()

        await self.codes.consume(row, now)
        await self.session.commit()

        user = await self.auth.get_or_create_by_email(fix_email)
        if not user.is_active:
            await self.session.commit()
            raise InvalidCode()

        tokens = await self.auth.issue_tokens(user)
        await self.session.commit()
        return tokens

    async def refresh(self, raw: str | None) -> TokenPair:
        """Меняет refresh-токен на новую пару (ротация).

        Args:
            raw: Refresh-токен из тела запроса.

        Returns:
            Новая пара токенов.

        Raises:
            InvalidToken: Токен пуст, неизвестен, отозван или просрочен.
        """
        return await self.auth.refresh(raw)

    async def logout(self, raw: str | None) -> None:
        """Отзывает refresh-токен; повторный вызов ничего не делает.

        Args:
            raw: Refresh-токен из тела запроса.
        """
        await self.auth.logout(raw)
