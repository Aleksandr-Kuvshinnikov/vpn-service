"""Отправка писем через Yandex Cloud Postbox (AWS-совместимый API SES v2).

SMTP с российского VPS наружу закрыт, а HTTPS работает, поэтому письма с кодами уходят через
HTTPS API: `POST https://postbox.cloud.yandex.net/v2/email/outbound-emails`. Запрос подписывается
по AWS Signature V4 статическим ключом сервисного аккаунта (регион `ru-central1`, сервис `ses`).
Подпись собрана вручную на стандартной библиотеке, чтобы не тащить в образ boto3.
Документация: https://yandex.cloud/ru/docs/postbox/operations/send-email
"""

import hashlib
import hmac
import json
import logging
from collections.abc import Callable
from datetime import UTC, datetime

import httpx

from app.integrations.email.exceptions import EmailError

logger = logging.getLogger(__name__)

DEFAULT_ENDPOINT = "https://postbox.cloud.yandex.net"
SEND_PATH = "/v2/email/outbound-emails"
REGION = "ru-central1"
SERVICE = "ses"


def _hmac(key: bytes, msg: str) -> bytes:
    return hmac.new(key, msg.encode(), hashlib.sha256).digest()


def sigv4_signature(
    *,
    method: str,
    path: str,
    query: str,
    headers: dict[str, str],
    payload: bytes,
    secret_key: str,
    region: str,
    service: str,
    amz_date: str,
) -> tuple[str, str, str]:
    """Считает подпись AWS Signature V4 для запроса.

    Args:
        method: HTTP-метод.
        path: Путь без запроса, уже в каноническом виде (для Postbox без спецсимволов).
        query: Каноническая строка запроса (пустая, если параметров нет).
        headers: Подписываемые заголовки (имена в любом регистре), обязательны `host`, `x-amz-date`.
        payload: Тело запроса.
        secret_key: Секретная часть статического ключа.
        region: Регион, например `ru-central1`.
        service: Имя сервиса в области действия подписи, для Postbox `ses`.
        amz_date: Время запроса `YYYYMMDDTHHMMSSZ`.

    Returns:
        Кортеж (подпись в hex, строка подписанных заголовков, область действия `credential scope`).
    """
    date = amz_date[:8]
    canon_headers = {k.lower(): " ".join(v.split()) for k, v in headers.items()}
    names = sorted(canon_headers)
    signed_headers = ";".join(names)
    canonical_request = "\n".join(
        [
            method,
            path,
            query,
            "".join(f"{n}:{canon_headers[n]}\n" for n in names),
            signed_headers,
            hashlib.sha256(payload).hexdigest(),
        ]
    )
    scope = f"{date}/{region}/{service}/aws4_request"
    string_to_sign = "\n".join(
        [
            "AWS4-HMAC-SHA256",
            amz_date,
            scope,
            hashlib.sha256(canonical_request.encode()).hexdigest(),
        ]
    )
    key = _hmac(("AWS4" + secret_key).encode(), date)
    for part in (region, service, "aws4_request"):
        key = _hmac(key, part)
    signature = hmac.new(key, string_to_sign.encode(), hashlib.sha256).hexdigest()
    return signature, signed_headers, scope


class PostboxEmailSender:
    """Отправляет текстовые письма методом SendEmail Yandex Cloud Postbox.

    Ключи и тексты ошибок сервиса в исключения и логи не попадают: в них бывают адреса и
    фрагменты запроса. Письмо идёт в двух версиях (текст и HTML), отслеживание не используется.
    """

    def __init__(
        self,
        access_key_id: str,
        secret_access_key: str,
        from_email: str,
        from_name: str = "Climb",
        endpoint: str = DEFAULT_ENDPOINT,
        timeout: float = 6.0,
        client: httpx.AsyncClient | None = None,
        now: Callable[[], datetime] | None = None,
    ) -> None:
        """Сохраняет настройки.

        Args:
            access_key_id: Идентификатор статического ключа сервисного аккаунта.
            secret_access_key: Секретная часть ключа.
            from_email: Адрес отправителя; адрес должен быть создан и подтверждён в Postbox.
            from_name: Имя отправителя в письме.
            endpoint: Адрес API (по умолчанию `https://postbox.cloud.yandex.net`).
            timeout: Таймаут запроса, секунды.
            client: HTTP-клиент (в тестах подменяется на клиент с `MockTransport`).
            now: Источник текущего времени (в тестах фиксируется).

        Raises:
            ValueError: Не заданы ключи или адрес отправителя.
        """
        if not access_key_id or not secret_access_key or not from_email:
            raise ValueError("Postbox access key, secret key and sender e-mail must be set")
        self._key_id = access_key_id
        self._secret = secret_access_key
        self._from = f"{from_name} <{from_email}>" if from_name else from_email
        base = endpoint.rstrip("/")
        self._url = base + SEND_PATH
        self._host = base.split("://", 1)[-1]
        self._timeout = timeout
        self._client = client
        self._now = now or (lambda: datetime.now(UTC))

    def _request(
        self, to: str, subject: str, text: str, html: str | None = None
    ) -> tuple[bytes, dict[str, str]]:
        """Собирает тело и подписанные заголовки запроса."""
        message_body = {"Text": {"Data": text, "Charset": "UTF-8"}}
        if html is not None:
            message_body["Html"] = {"Data": html, "Charset": "UTF-8"}
        body = json.dumps(
            {
                "FromEmailAddress": self._from,
                "Destination": {"ToAddresses": [to]},
                "Content": {
                    "Simple": {
                        "Subject": {"Data": subject, "Charset": "UTF-8"},
                        "Body": message_body,
                    }
                },
            },
            ensure_ascii=False,
        ).encode()
        amz_date = self._now().astimezone(UTC).strftime("%Y%m%dT%H%M%SZ")
        signed = {
            "content-type": "application/json",
            "host": self._host,
            "x-amz-date": amz_date,
        }
        signature, signed_headers, scope = sigv4_signature(
            method="POST",
            path=SEND_PATH,
            query="",
            headers=signed,
            payload=body,
            secret_key=self._secret,
            region=REGION,
            service=SERVICE,
            amz_date=amz_date,
        )
        headers = {
            "Content-Type": "application/json",
            "X-Amz-Date": amz_date,
            "Authorization": (
                f"AWS4-HMAC-SHA256 Credential={self._key_id}/{scope}, "
                f"SignedHeaders={signed_headers}, Signature={signature}"
            ),
        }
        return body, headers

    async def send(self, to: str, subject: str, text: str, html: str | None = None) -> None:
        """Отправляет письмо: текст и, если есть, HTML-версию.

        Args:
            to: Адрес получателя.
            subject: Тема письма.
            text: Текст письма.
            html: HTML-версия (multipart/alternative); None — письмо только текстовое.

        Raises:
            EmailError: Сервис недоступен или отклонил запрос (адрес, ключ, лимит).
        """
        body, headers = self._request(to, subject, text, html)
        try:
            if self._client is not None:
                resp = await self._client.post(
                    self._url, content=body, headers=headers, timeout=self._timeout
                )
            else:
                async with httpx.AsyncClient() as client:
                    resp = await client.post(
                        self._url, content=body, headers=headers, timeout=self._timeout
                    )
        except httpx.HTTPError as e:
            raise EmailError(f"Postbox request failed: {type(e).__name__}") from None

        if resp.status_code != 200:
            # Тело ответа в сообщение не кладём: в нём бывает адрес получателя.
            code = ""
            try:
                code = str(resp.json().get("Code") or "")
            except (ValueError, AttributeError):
                pass
            raise EmailError(
                f"Postbox rejected the request: HTTP {resp.status_code} {code}".strip()
            )

        try:
            message_id = resp.json().get("MessageId")
        except (ValueError, AttributeError):
            message_id = None
        logger.info("Login code e-mail accepted by Postbox, message_id=%s", message_id)
