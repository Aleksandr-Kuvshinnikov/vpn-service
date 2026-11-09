"""Отправка писем через HTTPS API Unisender Go (транзакционные письма).

SMTP с российского VPS наружу закрыт, а HTTPS работает, поэтому письма с кодами уходят через API.
Документация метода: https://godocs.unisender.ru/web-api-ref#email-send
"""

import logging

import httpx

from app.integrations.email.exceptions import EmailError

logger = logging.getLogger(__name__)

DEFAULT_BASE_URL = "https://goapi.unisender.ru"
SEND_PATH = "/ru/transactional/api/v1/email/send.json"


class UnisenderGoEmailSender:
    """Отправляет текстовые письма методом `email/send.json` Unisender Go.

    Ключ API передаётся заголовком `X-API-KEY`. Ни ключ, ни адрес получателя, ни тексты ошибок
    сервиса в исключения и логи не попадают: в них бывают адреса и фрагменты запроса.
    """

    def __init__(
        self,
        api_key: str,
        from_email: str,
        from_name: str = "Climb",
        base_url: str = DEFAULT_BASE_URL,
        timeout: float = 6.0,
        client: httpx.AsyncClient | None = None,
    ) -> None:
        """Сохраняет настройки.

        Args:
            api_key: Ключ API Unisender Go (пользовательский или проектный).
            from_email: Адрес отправителя; должен быть подтверждён в Unisender Go
                (домен с настроенными SPF и DKIM).
            from_name: Имя отправителя в письме.
            base_url: Адрес API; для аккаунтов в другом датацентре — `https://go1.unisender.ru`
                или `https://go2.unisender.ru`.
            timeout: Таймаут запроса, секунды.
            client: HTTP-клиент (в тестах подменяется на клиент с `MockTransport`).

        Raises:
            ValueError: Не заданы ключ или адрес отправителя.
        """
        if not api_key or not from_email:
            raise ValueError("Unisender Go api key and sender e-mail must be set")
        self._api_key = api_key
        self._from_email = from_email
        self._from_name = from_name
        self._url = base_url.rstrip("/") + SEND_PATH
        self._timeout = timeout
        self._client = client

    def _payload(self, to: str, subject: str, text: str, html: str | None = None) -> dict:
        """Собирает тело запроса.

        Ссылок в письме с кодом нет, поэтому отслеживание не включаем. Флаг skip_unsubscribe
        аккаунту Unisender Go не разрешён (ошибка 1588, нужен allow_skip_unsubscribe), поэтому
        его не передаём: сервис сам добавит служебную ссылку отписки.
        """
        body = {"plaintext": text}
        if html is not None:
            body["html"] = html
        return {
            "message": {
                "recipients": [{"email": to}],
                "subject": subject,
                "from_email": self._from_email,
                "from_name": self._from_name,
                "body": body,
                # Отслеживание отключено: ссылок нет, а пиксель и подмена адресов письму не нужны.
                "track_links": 0,
                "track_read": 0,
            }
        }

    async def send(self, to: str, subject: str, text: str, html: str | None = None) -> None:
        """Отправляет письмо: текст и, если есть, HTML-версию.

        Args:
            to: Адрес получателя.
            subject: Тема письма.
            text: Текст письма.
            html: HTML-версия (multipart/alternative); None — письмо только текстовое.

        Raises:
            EmailError: Сервис недоступен, отклонил запрос или не принял адрес получателя.
        """
        headers = {"X-API-KEY": self._api_key, "Content-Type": "application/json"}
        payload = self._payload(to, subject, text, html)
        try:
            if self._client is not None:
                resp = await self._client.post(
                    self._url, json=payload, headers=headers, timeout=self._timeout
                )
            else:
                async with httpx.AsyncClient() as client:
                    resp = await client.post(
                        self._url, json=payload, headers=headers, timeout=self._timeout
                    )
        except httpx.HTTPError as e:
            raise EmailError(f"Unisender Go request failed: {type(e).__name__}") from None

        if resp.status_code != 200:
            raise EmailError(f"Unisender Go rejected the request: HTTP {resp.status_code}")

        try:
            data = resp.json()
        except ValueError:
            raise EmailError("Unisender Go returned a non-JSON response") from None

        if data.get("status") != "success":
            code = data.get("code")
            raise EmailError(f"Unisender Go error: code {code}")

        failed = data.get("failed_emails") or {}
        if failed:
            # Статус причины (invalid, unsubscribed, blocked…) полезен в логе, адрес — нет.
            reasons = ",".join(sorted({str(v) for v in failed.values()}))
            raise EmailError(f"Unisender Go did not accept the recipient: {reasons}")

        logger.info("Login code e-mail accepted by Unisender Go, job_id=%s", data.get("job_id"))
