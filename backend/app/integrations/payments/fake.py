import json
from uuid import uuid4

from app.integrations.payments.base import CreatedPayment, PaymentEvent
from app.integrations.payments.exceptions import InvalidWebhook
from app.models.payment import Payment, PaymentStatus


class FakeProvider:
    name = "fake"

    async def create_payment(self, payment: Payment, description: str) -> CreatedPayment:
        provider_payment_id = uuid4().hex

        return CreatedPayment(
            provider_payment_id=provider_payment_id,
            confirmation_url=f"https://example.com/fake-pay/{provider_payment_id}",
        )

    async def parse_webhook(self, body: bytes, headers: dict[str, str]) -> PaymentEvent:

        try:
            data = json.loads(body)
            provider_payment_id = data["provider_payment_id"]
            status = PaymentStatus(data["status"])
        except (ValueError, KeyError, TypeError) as e:
            raise InvalidWebhook(f"Malformed fake webhook: {e!r}") from e

        if status == PaymentStatus.PENDING:
            raise InvalidWebhook("Webhook status must be succeeded or canceled")

        return PaymentEvent(provider_payment_id, status)
