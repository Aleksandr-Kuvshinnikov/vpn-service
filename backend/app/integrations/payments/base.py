from dataclasses import dataclass
from enum import StrEnum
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


class PaymentMethod(StrEnum):
    """Способ оплаты, который пользователь выбирает в боте или приложении.

    Выбор нужен платёжкам, где способ задаётся при создании заказа (FreeKassa). Остальные
    платёжки его игнорируют.
    """

    SBP = "sbp"
    CARD = "card"
    SBERPAY = "sberpay"


@dataclass(frozen=True)
class PayerInfo:
    """Сведения о плательщике, которые платёжка просит при создании заказа.

    Attributes:
        email: Почта плательщика: настоящая у пользователей приложения,
            `<telegram_id>@telegram.org` у пользователей бота.
        ip: IP плательщика: настоящий у приложения, адрес сервера бота у бота.
        method: Выбранный способ оплаты; None — платёжка выберет по умолчанию.
    """

    email: str
    ip: str
    method: PaymentMethod | None = None


class PaymentProvider(Protocol):
    name: str

    async def create_payment(
        self,
        payment: Payment,
        description: str,
        return_urls: ReturnUrls | None = None,
        payer: PayerInfo | None = None,
    ) -> CreatedPayment:
        """Регистрирует платёж в платёжке.

        Args:
            payment: Наш платёж.
            description: Описание для страницы оплаты.
            return_urls: Адреса возврата для этого платежа или None — тогда действуют
                общие адреса из кабинета платёжки. Платёжка, которая адреса на платёж не
                принимает, их игнорирует.
            payer: Почта, IP и способ оплаты плательщика; платёжки, которым они не нужны,
                игнорируют.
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
