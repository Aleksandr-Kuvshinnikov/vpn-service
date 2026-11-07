"""Платёжка RollyPay: создание платежа через API и разбор подписанных вебхуков."""

import hashlib
import hmac
import json
import logging
from decimal import Decimal, InvalidOperation
from uuid import uuid4

import httpx

from app.integrations.payments.base import (
    CreatedPayment,
    PayerInfo,
    PaymentEvent,
    ReturnUrls,
)
from app.integrations.payments.exceptions import InvalidWebhook, PaymentProviderError
from app.models.payment import Payment, PaymentStatus

logger = logging.getLogger(__name__)

# Типы событий, которые меняют платёж. Остальные разбираются в parse_webhook отдельно.
PAID_EVENT = "payment.paid"
CANCEL_EVENTS = frozenset({"payment.canceled", "payment.expired"})
CREATED_EVENT = "payment.created"
# Возврат и чарджбек приходят уже после оплаты: подписку автоматически не забираем,
# решение за человеком.
MANUAL_EVENTS = frozenset({"payment.chargeback", "payment.refunded", "refund_request.completed"})


def format_amount(kopecks: int) -> str:
    """Переводит копейки в строку рублей для API, не используя float.

    Args:
        kopecks: Сумма в копейках (неотрицательная).

    Returns:
        Строка вида "120.00".
    """
    rubles, rest = divmod(kopecks, 100)
    return f"{rubles}.{rest:02d}"


def parse_amount(value: object) -> int:
    """Переводит сумму из вебхука ("120.00") в копейки.

    Args:
        value: Значение поля `amount`.

    Returns:
        Сумма в копейках.

    Raises:
        InvalidWebhook: Не строка, не число, отрицательная сумма или дробные копейки.
    """
    if not isinstance(value, str):
        raise InvalidWebhook("amount must be a string")
    try:
        kopecks = Decimal(value) * 100
    except InvalidOperation as e:
        raise InvalidWebhook(f"amount is not a number: {e!r}") from e
    if not kopecks.is_finite() or kopecks < 0 or kopecks != kopecks.to_integral_value():
        raise InvalidWebhook("amount must be a non-negative sum with at most 2 decimals")
    return int(kopecks)


class RollyPayProvider:
    """Платёжка RollyPay (https://docs.rollypay.io).

    Создаёт платёж запросом `POST /api/v1/payments` и принимает вебхуки с подписью
    HMAC-SHA256 от `signing_secret` кассы. Адрес для вебхуков (callback_url) задаётся
    в кабинете кассы, а не в запросе.

    Attributes:
        name: Имя платёжки; сохраняется в Payment.provider и стоит в адресе вебхука.
    """

    name = "rollypay"

    def __init__(
        self,
        api_key: str,
        signing_secret: str,
        base_url: str = "https://rollypay.io",
        test: bool = False,
        timeout: float = 10.0,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        """Сохраняет ключи и параметры соединения.

        Args:
            api_key: Ключ API кассы (заголовок X-API-Key).
            signing_secret: Секрет подписи вебхуков кассы.
            base_url: Адрес RollyPay без завершающего слэша.
            test: Тестовый режим: платежи создаются как sandbox, и тестовые вебхуки
                принимаются. В боевом режиме тестовые события игнорируются, иначе
                тест-платёж можно «оплатить» кнопкой и получить подписку бесплатно.
            timeout: Таймаут запросов к API, секунды.
            transport: Транспорт httpx; подменяется в тестах, чтобы не ходить в сеть.

        Raises:
            ValueError: Пустой ключ или секрет: с пустым секретом подпись подделал бы любой.
        """
        if not api_key or not signing_secret:
            raise ValueError("RollyPay api_key and signing_secret must be set")
        self._api_key = api_key
        self._signing_secret = signing_secret.encode()
        self._base_url = base_url.rstrip("/")
        self.test = test
        self._timeout = timeout
        self._transport = transport

    async def create_payment(
        self,
        payment: Payment,
        description: str,
        return_urls: ReturnUrls | None = None,
        payer: PayerInfo | None = None,
    ) -> CreatedPayment:
        """Создаёт платёж в RollyPay и возвращает ссылку на оплату.

        Номер заказа (`order_id`) — наш ID платежа. На каждый запрос уходит новый
        `X-Nonce`: RollyPay отвергает повтор nonce в течение 10 минут.

        Args:
            payment: Наш платёж: сумма и ID берутся из него.
            description: Описание для страницы оплаты.
            return_urls: Адреса возврата на этот платёж (`success_redirect_url` и
                `fail_redirect_url`); None — действуют общие адреса из кабинета.
            payer: Данные плательщика (RollyPay их не просит, не используются).

        Returns:
            ID платежа в RollyPay и ссылка `pay_url`.

        Raises:
            PaymentProviderError: Сеть, таймаут, ответ не 2xx или ответ без payment_id/pay_url.
        """
        body = {
            "amount": format_amount(payment.amount_kopecks),
            "payment_currency": "RUB",
            "order_id": str(payment.id),
            "description": description,
            "test": self.test,
        }
        if return_urls is not None:
            body["success_redirect_url"] = return_urls.success
            body["fail_redirect_url"] = return_urls.fail
        headers = {"X-API-Key": self._api_key, "X-Nonce": str(uuid4())}

        try:
            async with httpx.AsyncClient(
                base_url=self._base_url, timeout=self._timeout, transport=self._transport
            ) as http:
                resp = await http.post("/api/v1/payments", json=body, headers=headers)
        except (httpx.TimeoutException, httpx.TransportError) as e:
            raise PaymentProviderError(f"RollyPay request failed: {e!r}") from e

        if not resp.is_success:
            raise PaymentProviderError(
                f"RollyPay returned {resp.status_code} for payment {payment.id}: {resp.text[:200]}"
            )

        try:
            data = resp.json()
            payment_id = data["payment_id"]
            pay_url = data["pay_url"]
        except (ValueError, KeyError, TypeError) as e:
            raise PaymentProviderError(f"Unexpected RollyPay response: {e!r}") from e

        if not isinstance(payment_id, str) or not payment_id or not isinstance(pay_url, str):
            raise PaymentProviderError("RollyPay response has empty payment_id or pay_url")

        return CreatedPayment(provider_payment_id=payment_id, confirmation_url=pay_url)

    def _check_signature(self, body: bytes, headers: dict[str, str]) -> None:
        """Проверяет подпись вебхука: HMAC-SHA256 от «X-Timestamp.тело» (hex).

        Подпись считается по сырым байтам тела. Сравнение за постоянное время.
        Допустимое окно для X-Timestamp RollyPay не описывает, поэтому по времени
        вебхук не отбраковывается: повтор безопасен, платёж обрабатывается один раз.

        Args:
            body: Сырое тело запроса.
            headers: Заголовки запроса; имена сравниваются без учёта регистра.

        Raises:
            InvalidWebhook: Нет заголовков подписи или подпись неверна.
        """
        lowered = {k.lower(): v for k, v in headers.items()}
        signature = lowered.get("x-signature")
        timestamp = lowered.get("x-timestamp")
        if not signature or not timestamp:
            raise InvalidWebhook("Missing X-Signature or X-Timestamp")

        expected = hmac.new(
            self._signing_secret, timestamp.encode() + b"." + body, hashlib.sha256
        ).hexdigest()
        if not hmac.compare_digest(expected.encode(), signature.strip().lower().encode()):
            raise InvalidWebhook("Bad signature")

    async def parse_webhook(self, body: bytes, headers: dict[str, str]) -> PaymentEvent | None:
        """Проверяет подпись вебхука и превращает его в событие платежа.

        Соответствие событий RollyPay статусам платежа:
        - `payment.paid` — SUCCEEDED (с суммой из вебхука для сверки);
        - `payment.canceled`, `payment.expired` — CANCELED;
        - `payment.created` — None (оплаты ещё нет);
        - `payment.chargeback`, `payment.refunded`, `refund_request.completed` — None и
          предупреждение «needs manual check»: подписку автоматически не отзываем;
        - любое другое событие — None и запись в лог;
        - тестовое событие (`test: true`) при выключенном тестовом режиме — None.

        Args:
            body: Сырое тело запроса (подпись считается по байтам).
            headers: Заголовки запроса.

        Returns:
            Событие для обработки платежа или None, если менять в платеже нечего.

        Raises:
            InvalidWebhook: Нет заголовков подписи, подпись неверна, тело не JSON-объект,
                нет ID платежа или у `payment.paid` нет корректной суммы.
        """
        self._check_signature(body, headers)

        try:
            data = json.loads(body)
        except ValueError as e:
            raise InvalidWebhook(f"Malformed RollyPay webhook: {e!r}") from e
        if not isinstance(data, dict):
            raise InvalidWebhook("RollyPay webhook body must be a JSON object")

        event_type = data.get("event_type")
        payment_id = data.get("payment_id")

        is_test = data.get("test") is True or headers_flag(headers, "x-test-mode")
        if is_test and not self.test:
            logger.warning(
                "Test RollyPay webhook %s for %s ignored: test mode is off", event_type, payment_id
            )
            return None

        if event_type == CREATED_EVENT:
            return None

        if event_type in MANUAL_EVENTS:
            logger.warning(
                "RollyPay %s for payment %s — needs manual check", event_type, payment_id
            )
            return None

        if event_type != PAID_EVENT and event_type not in CANCEL_EVENTS:
            logger.info("Unknown RollyPay event %r for payment %s ignored", event_type, payment_id)
            return None

        if not isinstance(payment_id, str) or not payment_id:
            raise InvalidWebhook("payment_id must be a non-empty string")

        if event_type in CANCEL_EVENTS:
            return PaymentEvent(payment_id, PaymentStatus.CANCELED)

        return PaymentEvent(payment_id, PaymentStatus.SUCCEEDED, parse_amount(data.get("amount")))


def headers_flag(headers: dict[str, str], name: str) -> bool:
    """Возвращает True, если булев заголовок выставлен в «true» (имя — без учёта регистра).

    Args:
        headers: Заголовки запроса.
        name: Имя заголовка в нижнем регистре.

    Returns:
        True для значения «true» в любом регистре.
    """
    return any(k.lower() == name and v.strip().lower() == "true" for k, v in headers.items())
