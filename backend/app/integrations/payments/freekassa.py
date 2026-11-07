"""Платёжка FreeKassa (API): создание заказа с подписью HMAC и разбор подписанных уведомлений."""

import hashlib
import hmac
import ipaddress
import logging
import time
from urllib.parse import parse_qs

import httpx

from app.integrations.payments.base import (
    CreatedPayment,
    PayerInfo,
    PaymentEvent,
    PaymentMethod,
    ReturnUrls,
)
from app.integrations.payments.exceptions import InvalidWebhook, PaymentProviderError
from app.integrations.payments.rollypay import parse_amount
from app.models.payment import Payment, PaymentStatus

logger = logging.getLogger(__name__)

# Адреса, с которых FreeKassa присылает уведомления (https://docs.freekassa.net, раздел 1.4).
DEFAULT_ALLOWED_IPS = (
    "168.119.157.136",
    "168.119.60.227",
    "178.154.197.79",
    "51.250.54.238",
)
CURRENCY = "RUB"
# ID платёжных систем FreeKassa (параметр `i`): СБП (API), карты РФ (API), SberPay.
METHOD_IDS = {
    PaymentMethod.SBP: 44,
    PaymentMethod.CARD: 36,
    PaymentMethod.SBERPAY: 43,
}
DEFAULT_METHOD = PaymentMethod.SBP
# Заголовок, в который эндпоинт вебхука кладёт IP клиента (получен через Caddy и uvicorn).
CLIENT_IP_HEADER = "x-client-ip"

_last_nonce = 0


def next_nonce() -> int:
    """Возвращает `nonce` для запроса к API: строго больше предыдущего (требование FreeKassa).

    Берётся время в миллисекундах; если два запроса пришлись на одну миллисекунду или часы
    отстали, значение увеличивается на единицу.
    """
    global _last_nonce
    _last_nonce = max(_last_nonce + 1, int(time.time() * 1000))
    return _last_nonce


def sign_request(data: dict[str, object], api_key: str) -> str:
    """Подпись запроса к API FreeKassa (раздел 2.2 документации).

    Ключи тела (без `signature`) сортируются по алфавиту, значения соединяются через `|`,
    от строки берётся HMAC-SHA256 с API-ключом.

    Args:
        data: Тело запроса, включая `shopId` и `nonce`.
        api_key: API-ключ магазина.

    Returns:
        Подпись в hex.
    """
    payload = "|".join(str(data[key]) for key in sorted(data))
    return hmac.new(api_key.encode(), payload.encode(), hashlib.sha256).hexdigest()


def json_amount(kopecks: int) -> int | float:
    """Сумма для JSON-тела: целое при круглых рублях, иначе число с копейками.

    Подпись строится из строкового вида значений, а сервер FreeKassa разбирает JSON в число и
    подписывает уже его (в PHP `120.00` превращается в `120`). Поэтому сумма уходит числом,
    а в подпись попадает его краткая запись: `120` и `99.5`, а не `120.00` и `99.50`.
    """
    rubles, rest = divmod(kopecks, 100)
    return rubles if rest == 0 else kopecks / 100


def _md5(*parts: str) -> str:
    """MD5 от частей, соединённых двоеточием (так FreeKassa считает подпись уведомления)."""
    return hashlib.md5(":".join(parts).encode(), usedforsecurity=False).hexdigest()


class FreeKassaProvider:
    """Платёжка FreeKassa, интеграция через API (https://docs.freekassa.net, раздел 2).

    Платёж создаётся запросом `POST https://api.fk.life/v1/orders/create` (JSON): `shopId`,
    `nonce`, `signature`, `paymentId` (наш ID платежа), `i` (способ оплаты), `email`, `ip`,
    `amount`, `currency`. В ответе приходит `location` — страница оплаты.

    Уведомление (form-data, POST) проверяется тремя способами: IP отправителя входит в список
    FreeKassa, `MERCHANT_ID` наш, `SIGN = md5(MERCHANT_ID:AMOUNT:секрет2:MERCHANT_ORDER_ID)`
    (разделы 1.4 и 1.7). `MERCHANT_ORDER_ID` — это наш `paymentId`. Сумму из уведомления
    сверяет PaymentService. FreeKassa ждёт в ответ текст `YES` (его выдаёт эндпоинт по `ack_body`).

    Attributes:
        name: Имя платёжки; сохраняется в Payment.provider и стоит в адресе вебхука.
        ack_body: Текст ответа на принятое уведомление.
    """

    name = "freekassa"
    ack_body = "YES"

    def __init__(
        self,
        merchant_id: str,
        api_key: str,
        secret2: str,
        api_url: str = "https://api.fk.life/v1",
        allowed_ips: tuple[str, ...] | frozenset[str] = DEFAULT_ALLOWED_IPS,
        fallback_ip: str = "94.228.166.215",
        timeout: float = 10.0,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        """Сохраняет ключи магазина и параметры соединения.

        Args:
            merchant_id: ID магазина (число в строке; он же `shopId` в API).
            api_key: API-ключ магазина (подпись запросов к API).
            secret2: Секретное слово 2 (подпись уведомлений).
            api_url: Адрес API без завершающего слэша.
            allowed_ips: Адреса FreeKassa, с которых принимаются уведомления.
            fallback_ip: IP плательщика на случай, если настоящий неизвестен или не публичный
                (127.0.0.1, 172.18.x и подобные FreeKassa не подходят).
            timeout: Таймаут запроса к API, секунды.
            transport: Транспорт httpx; подменяется в тестах, чтобы не ходить в сеть.

        Raises:
            ValueError: Пустой ключ, нечисловой ID магазина или непубличный `fallback_ip`.
        """
        if not merchant_id or not api_key or not secret2:
            raise ValueError("FreeKassa merchant_id, api_key and secret2 must be set")
        if not merchant_id.isdigit():
            raise ValueError("FreeKassa merchant_id must be a number")
        if not self._is_public_ip(fallback_ip):
            raise ValueError("FreeKassa fallback_ip must be a public IP address")
        self._merchant_id = merchant_id
        self._api_key = api_key
        self._secret2 = secret2
        self._api_url = api_url.rstrip("/")
        self._allowed_ips = frozenset(allowed_ips)
        self._fallback_ip = fallback_ip
        self._timeout = timeout
        self._transport = transport

    @staticmethod
    def _is_public_ip(value: str) -> bool:
        """True, если строка — публичный IP-адрес (не loopback, не частный, не служебный)."""
        try:
            return ipaddress.ip_address(value).is_global
        except ValueError:
            return False

    async def create_payment(
        self,
        payment: Payment,
        description: str,
        return_urls: ReturnUrls | None = None,
        payer: PayerInfo | None = None,
    ) -> CreatedPayment:
        """Создаёт заказ в FreeKassa и возвращает ссылку на оплату.

        Адреса возврата и уведомлений FreeKassa берёт из кабинета (переопределить их на заказ
        можно только по заявке в поддержку), поэтому `return_urls` и `description` не
        используются. IP плательщика, если он не публичный, заменяется на `fallback_ip`.

        Args:
            payment: Наш платёж: ID и сумма берутся из него.
            description: Не используется.
            return_urls: Не используется.
            payer: Почта, IP и способ оплаты (по умолчанию СБП).

        Returns:
            Номер заказа (наш ID платежа) как ID в платёжке и ссылка `location` из ответа.

        Raises:
            PaymentProviderError: Нет данных плательщика, сеть или таймаут, ответ не 2xx или
                с `type`, отличным от `success`, ответ без ссылки.
        """
        if payer is None or not payer.email:
            raise PaymentProviderError("FreeKassa needs the payer e-mail")
        ip = payer.ip if self._is_public_ip(payer.ip) else self._fallback_ip
        if ip != payer.ip:
            logger.warning("Payer IP %r is not public, using the fallback address", payer.ip)

        order_id = str(payment.id)
        body: dict[str, object] = {
            "shopId": int(self._merchant_id),
            "nonce": next_nonce(),
            "paymentId": order_id,
            "i": METHOD_IDS[payer.method or DEFAULT_METHOD],
            "email": payer.email,
            "ip": ip,
            "amount": json_amount(payment.amount_kopecks),
            "currency": CURRENCY,
        }
        body["signature"] = sign_request(body, self._api_key)

        try:
            async with httpx.AsyncClient(
                timeout=self._timeout, transport=self._transport, follow_redirects=False
            ) as http:
                resp = await http.post(f"{self._api_url}/orders/create", json=body)
        except (httpx.TimeoutException, httpx.TransportError) as e:
            raise PaymentProviderError(f"FreeKassa request failed: {e!r}") from e

        if not (resp.is_success or resp.is_redirect):
            raise PaymentProviderError(
                f"FreeKassa returned {resp.status_code} for payment {payment.id}: {resp.text[:200]}"
            )

        location = resp.headers.get("location")
        try:
            data = resp.json()
        except ValueError:
            data = None
        if isinstance(data, dict):
            if data.get("type") not in (None, "success"):
                raise PaymentProviderError(
                    f"FreeKassa refused payment {payment.id}: {str(data)[:200]}"
                )
            location = data.get("location") or location

        if not isinstance(location, str) or not location.startswith("https://"):
            raise PaymentProviderError("FreeKassa response has no payment link")
        return CreatedPayment(provider_payment_id=order_id, confirmation_url=location)

    async def parse_webhook(self, body: bytes, headers: dict[str, str]) -> PaymentEvent | None:
        """Проверяет уведомление FreeKassa и превращает его в событие «оплачено».

        FreeKassa присылает уведомления только об успешной оплате, поэтому любое прошедшее
        проверку уведомление — SUCCEEDED с суммой для сверки. Повторное уведомление по тому же
        заказу даёт то же событие; двойное продление исключает PaymentService (оплаченный
        платёж больше не обрабатывается).

        Args:
            body: Сырое тело (form-data, `application/x-www-form-urlencoded`).
            headers: Заголовки; IP клиента — в `x-client-ip` (его выставляет эндпоинт).

        Returns:
            Событие оплаты.

        Raises:
            InvalidWebhook: IP не из списка FreeKassa, чужой MERCHANT_ID, неверная подпись,
                нет нужных полей или сумма некорректна.
        """
        lowered = {k.lower(): v for k, v in headers.items()}
        ip = lowered.get(CLIENT_IP_HEADER, "")
        if ip not in self._allowed_ips:
            logger.warning("FreeKassa webhook from a foreign IP %r rejected", ip)
            raise InvalidWebhook("Sender IP is not allowed")

        try:
            form = parse_qs(body.decode("utf-8"), keep_blank_values=True)
        except UnicodeDecodeError as e:
            raise InvalidWebhook(f"Malformed FreeKassa webhook: {e!r}") from e

        def field(name: str) -> str:
            values = form.get(name)
            if not values or not values[0]:
                raise InvalidWebhook(f"Missing {name}")
            return values[0]

        merchant_id = field("MERCHANT_ID")
        amount = field("AMOUNT")
        order_id = field("MERCHANT_ORDER_ID")
        sign = field("SIGN")

        if merchant_id != self._merchant_id:
            raise InvalidWebhook("Unknown MERCHANT_ID")
        expected = _md5(merchant_id, amount, self._secret2, order_id)
        if not hmac.compare_digest(expected.encode(), sign.strip().lower().encode()):
            raise InvalidWebhook("Bad signature")

        return PaymentEvent(order_id, PaymentStatus.SUCCEEDED, parse_amount(amount))
