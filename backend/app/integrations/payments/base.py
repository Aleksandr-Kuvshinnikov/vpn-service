from dataclasses import dataclass
from typing import Protocol

from app.models.payment import Payment, PaymentStatus


@dataclass(frozen=True)
class CreatedPayment:
    provider_payment_id: str
    confirmation_url: str


@dataclass(frozen=True)
class PaymentEvent:
    """Итог вебхука платёжки в общем виде.

    Attributes:
        provider_payment_id: ID платежа в платёжке.
        status: Новый статус платежа.
        amount_kopecks: Сумма, которую платёжка указала в вебхуке, в копейках; None, если
            платёжка суммы не присылает (тогда сверка с нашим платежом не выполняется).
    """

    provider_payment_id: str
    status: PaymentStatus
    amount_kopecks: int | None = None


@dataclass(frozen=True)
class ReturnUrls:
    """Куда платёжка возвращает пользователя после оплаты.

    Attributes:
        success: Адрес после успешной оплаты.
        fail: Адрес после неудачной оплаты.
    """

    success: str
    fail: str


class PaymentProvider(Protocol):
    name: str

    async def create_payment(
        self, payment: Payment, description: str, return_urls: ReturnUrls | None = None
    ) -> CreatedPayment:
        """Регистрирует платёж в платёжке.

        Args:
            payment: Наш платёж.
            description: Описание для страницы оплаты.
            return_urls: Адреса возврата для этого платежа или None — тогда действуют
                общие адреса из кабинета платёжки. Платёжка, которая адреса на платёж не
                принимает, их игнорирует.
        """
        ...

    async def parse_webhook(self, body: bytes, headers: dict[str, str]) -> PaymentEvent | None:
        """Проверяет вебхук и разбирает его в событие.

        Returns:
            Событие, которое нужно применить к платежу, или None, если вебхук проверку
            прошёл, но менять в платеже нечего (промежуточное, тестовое или неизвестное событие).

        Raises:
            InvalidWebhook: Вебхук не прошёл проверку (подпись, структура).
        """
        ...
