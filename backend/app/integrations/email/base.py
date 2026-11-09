"""Интерфейс отправки писем: код входа не знает, каким способом письмо уйдёт."""

from typing import Protocol


class EmailSender(Protocol):
    """Отправитель писем.

    Способ (SMTP, Unisender Go, консоль) выбирает `build_email_sender`.
    """

    async def send(self, to: str, subject: str, text: str, html: str | None = None) -> None:
        """Отправляет письмо: текст и, если есть, HTML-версию.

        Args:
            to: Адрес получателя.
            subject: Тема письма.
            text: Текстовая версия письма (обязательна: для простых клиентов и спам-фильтров).
            html: HTML-версия или None.

        Raises:
            EmailError: Письмо не отправлено.
        """
        ...
