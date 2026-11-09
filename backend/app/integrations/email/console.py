"""Отправитель для разработки: печатает письмо в лог вместо отправки."""

import logging

logger = logging.getLogger(__name__)


class ConsoleEmailSender:
    """Пишет письмо (вместе с кодом) в лог. Допустим только в dev-окружении.

    В проде код входа в лог попадать не должен, поэтому `build_email_sender`
    не создаёт этот отправитель при `app_env != "dev"`.
    """

    async def send(self, to: str, subject: str, text: str, html: str | None = None) -> None:
        """Записывает письмо в лог.

        Args:
            to: Адрес получателя.
            subject: Тема письма.
            text: Текст письма.
            html: HTML-версия (multipart/alternative); None — письмо только текстовое.
        """
        logger.warning("DEV e-mail to %s | %s | %s", to, subject, text)
