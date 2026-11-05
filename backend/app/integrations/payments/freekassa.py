"""Платёжка FreeKassa (SCI): ссылка на оплату с подписью и разбор подписанных уведомлений."""

import hashlib
import hmac
import logging
from urllib.parse import parse_qs, urlencode

from app.integrations.payments.base import CreatedPayment, PaymentEvent, ReturnUrls
from app.integrations.payments.exceptions import InvalidWebhook
from app.integrations.payments.rollypay import format_amount, parse_amount
from app.models.payment import Payment, PaymentStatus

logger = logging.getLogger(__name__)

# Адреса, с которых FreeKassa присылает уведомления (https://docs.freekassa.net, раздел SCI).
DEFAULT_ALLOWED_IPS = (
    "168.119.157.136",
    "168.119.60.227",
    "178.154.197.79",
    "51.250.54.238",
)
CURRENCY = "RUB"
# Заголовок, в который эндпоинт вебхука кладёт IP клиента (получен через Caddy и uvicorn).
CLIENT_IP_HEADER = "x-client-ip"


def _md5(*parts: str) -> str:
    """MD5 от частей, соединённых двоеточием (так FreeKassa считает обе подписи)."""
    return hashlib.md5(":".join(parts).encode(), usedforsecurity=False).hexdigest()


class FreeKassaProvider:
    """Платёжка FreeKassa, форма оплаты SCI (https://docs.freekassa.net).

    Платёж создаётся без запроса к API: это ссылка `https://pay.fk.money/?m=...&s=...`, где
    подпись `s = md5(m:oa:секрет1:RUB:o)`. Номер заказа `o` — наш ID платежа, он же приходит в
    уведомлении как `MERCHANT_ORDER_ID`, по нему мы находим платёж.

    Уведомление (form-data, POST) проверяется тремя способами: IP отправителя входит в список
    FreeKassa, `MERCHANT_ID` наш, `SIGN = md5(MERCHANT_ID:AMOUNT:секрет2:MERCHANT_ORDER_ID)`.
    Сумму из уведомления потом сверяет PaymentService с суммой нашего платежа. FreeKassa
    ждёт в ответ текст `YES` (его выдаёт эндпоинт по `ack_body`).

    Attributes:
        name: Имя платёжки; сохраняется в Payment.provider и стоит в адресе вебхука.
        ack_body: Текст ответа на принятое уведомление.
    """

    name = "freekassa"
    ack_body = "YES"

    def __init__(
        self,
        merchant_id: str,
        secret1: str,
        secret2: str,
        pay_url: str = "https://pay.fk.money/",
        allowed_ips: tuple[str, ...] | frozenset[str] = DEFAULT_ALLOWED_IPS,
    ) -> None:
        """Сохраняет ключи магазина.

        Args:
            merchant_id: ID магазина.
            secret1: Секретное слово 1 (подпись формы оплаты).
            secret2: Секретное слово 2 (подпись уведомлений).
            pay_url: Адрес формы оплаты.
            allowed_ips: Адреса FreeKassa, с которых принимаются уведомления.

        Raises:
            ValueError: Пустой ID или секрет: с пустым секретом подпись подделал бы любой.
        """
        if not merchant_id or not secret1 or not secret2:
            raise ValueError("FreeKassa merchant_id, secret1 and secret2 must be set")
        self._merchant_id = merchant_id
        self._secret1 = secret1
        self._secret2 = secret2
        self._pay_url = pay_url
        self._allowed_ips = frozenset(allowed_ips)

    async def create_payment(
        self, payment: Payment, description: str, return_urls: ReturnUrls | None = None
    ) -> CreatedPayment:
        """Собирает ссылку на оплату; в сеть не ходит.

        FreeKassa не принимает адреса возврата на отдельный платёж: они одни на магазин и
        задаются в кабинете, поэтому `return_urls` и `description` игнорируются.

        Args:
            payment: Наш платёж: ID и сумма берутся из него.
            description: Не используется (форма оплаты описания не принимает).
            return_urls: Не используется.

        Returns:
            Номер заказа (наш ID платежа) как ID в платёжке и готовая ссылка на оплату.
        """
        order_id = str(payment.id)
        amount = format_amount(payment.amount_kopecks)
        sign = _md5(self._merchant_id, amount, self._secret1, CURRENCY, order_id)
        query = urlencode(
            {
                "m": self._merchant_id,
                "oa": amount,
                "currency": CURRENCY,
                "o": order_id,
                "s": sign,
                "lang": "ru",
            }
        )
        return CreatedPayment(
            provider_payment_id=order_id, confirmation_url=f"{self._pay_url}?{query}"
        )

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
