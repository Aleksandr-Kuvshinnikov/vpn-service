"""Интерфейс отправки писем: код входа не знает, каким способом письмо уйдёт."""

from typing import Protocol


class EmailSender(Protocol):
    """Отправитель писем.

    Способ (SMTP, Unisender Go, консоль) выбирает `build_email_sender`.
    """

    async def send(self, to: str, subject: str, text: str) -> None:
        """Отправляет текстовое письмо.

        Args:
            to: Адрес получателя.
            subject: Тема письма.
            text: Текст письма (без HTML).

        Raises:
            EmailError: Письмо не отправлено.
        """
        ...
