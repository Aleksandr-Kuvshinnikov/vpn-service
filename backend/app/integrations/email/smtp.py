"""Отправка писем по SMTP через стандартную библиотеку."""

import asyncio
import smtplib
import ssl
from email.message import EmailMessage

from app.integrations.email.exceptions import EmailError


class SmtpEmailSender:
    """Отправляет письма через SMTP-сервер (STARTTLS или SSL).

    `smtplib` синхронный, поэтому отправка идёт в потоке (`asyncio.to_thread`), а не
    блокирует цикл событий. Дополнительных зависимостей не нужно.
    """

    def __init__(
        self,
        host: str,
        port: int,
        user: str,
        password: str,
        sender: str,
        security: str = "starttls",
        timeout: float = 6.0,
    ) -> None:
        """Сохраняет настройки подключения.

        Args:
            host: SMTP-сервер.
            port: Порт.
            user: Логин; пустая строка — без авторизации.
            password: Пароль.
            sender: Адрес в поле From.
            security: «starttls» или «ssl».
            timeout: Таймаут подключения и операций, секунды.

        Raises:
            ValueError: Не заданы хост или отправитель, либо неизвестный режим защиты.
        """
        if not host or not sender:
            raise ValueError("SMTP host and sender must be set")
        if security not in ("starttls", "ssl"):
            raise ValueError("SMTP security must be 'starttls' or 'ssl'")
        self._host = host
        self._port = port
        self._user = user
        self._password = password
        self._sender = sender
        self._security = security
        self._timeout = timeout

    def _send_sync(self, message: EmailMessage) -> None:
        """Отправляет письмо в текущем (рабочем) потоке."""
        context = ssl.create_default_context()
        if self._security == "ssl":
            server: smtplib.SMTP = smtplib.SMTP_SSL(
                self._host, self._port, timeout=self._timeout, context=context
            )
        else:
            server = smtplib.SMTP(self._host, self._port, timeout=self._timeout)
        with server:
            if self._security == "starttls":
                server.starttls(context=context)
            if self._user:
                server.login(self._user, self._password)
            server.send_message(message)

    async def send(self, to: str, subject: str, text: str, html: str | None = None) -> None:
        """Отправляет письмо: текст и, если есть, HTML-версию (multipart/alternative).

        Args:
            to: Адрес получателя.
            subject: Тема письма.
            text: Текст письма.
            html: HTML-версия (multipart/alternative); None — письмо только текстовое.

        Raises:
            EmailError: Сервер недоступен, отказал или превышен таймаут. Тексты ошибок
                сервера в сообщение не попадают: в них бывают адреса и логины.
        """
        message = EmailMessage()
        message["From"] = self._sender
        message["To"] = to
        message["Subject"] = subject
        message.set_content(text)
        if html is not None:
            message.add_alternative(html, subtype="html")
        try:
            await asyncio.to_thread(self._send_sync, message)
        except (smtplib.SMTPException, OSError) as e:
            raise EmailError(f"SMTP send failed: {type(e).__name__}") from None
