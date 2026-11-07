"""Фейковая платёжка для разработки и тестов: платит «понарошку», подписи нет."""

import json
from uuid import uuid4

from app.integrations.payments.base import (
    CreatedPayment,
    PayerInfo,
    PaymentEvent,
    ReturnUrls,
)
from app.integrations.payments.exceptions import InvalidWebhook
from app.models.payment import Payment, PaymentStatus


class FakeProvider:
    """Платёжка-заглушка: выдаёт ссылку-пустышку и принимает вебхуки без проверки подписи.

    Годится только для разработки: любой, кто знает ID платежа, может «оплатить» его,
    отправив вебхук. На сервере нужна настоящая платёжка (см. настройку payment_provider).

    Attributes:
        name: Имя платёжки; сохраняется в Payment.provider.
    """

    name = "fake"

    async def create_payment(
        self,
        payment: Payment,
        description: str,
        return_urls: ReturnUrls | None = None,
        payer: PayerInfo | None = None,
    ) -> CreatedPayment:
        """Регистрирует платёж «в платёжке»: придумывает ID и ссылку на оплату.

        Args:
            payment: Наш платёж (фейку он не нужен, интерфейс общий).
            description: Описание платежа для страницы оплаты (здесь не используется).
            return_urls: Адреса возврата (фейк их не использует).
            payer: Данные плательщика (не используются).

        Returns:
            Случайный ID платежа и ссылка на несуществующую страницу оплаты.
        """
        provider_payment_id = uuid4().hex

        return CreatedPayment(
            provider_payment_id=provider_payment_id,
            confirmation_url=f"https://example.com/fake-pay/{provider_payment_id}",
        )

    async def parse_webhook(self, body: bytes, headers: dict[str, str]) -> PaymentEvent:
        """Разбирает вебхук вида {"provider_payment_id": "...", "status": "succeeded"}.

        Подпись не проверяется (это фейк). Зато структура проверяется строго, чтобы
        мусор не дошёл до запроса в БД: ID должен быть непустой строкой.

        Args:
            body: Сырое тело запроса.
            headers: Заголовки запроса (здесь не используются).

        Returns:
            Событие: ID платежа и новый статус (succeeded или canceled).

        Raises:
            InvalidWebhook: Битый JSON, нет полей, ID не строка или статус не из списка.
        """
        try:
            data = json.loads(body)
            provider_payment_id = data["provider_payment_id"]
            status = PaymentStatus(data["status"])
        except (ValueError, KeyError, TypeError) as e:
            raise InvalidWebhook(f"Malformed fake webhook: {e!r}") from e

        if not isinstance(provider_payment_id, str) or not provider_payment_id:
            raise InvalidWebhook("provider_payment_id must be a non-empty string")

        if status == PaymentStatus.PENDING:
            raise InvalidWebhook("Webhook status must be succeeded or canceled")

        return PaymentEvent(provider_payment_id, status)
