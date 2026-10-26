from dataclasses import dataclass
from typing import Protocol

from app.models.payment import Payment, PaymentStatus


@dataclass(frozen=True)
class CreatedPayment:
    provider_payment_id: str
    confirmation_url: str


@dataclass(frozen=True)
class PaymentEvent:
    provider_payment_id: str
    status: PaymentStatus


class PaymentProvider(Protocol):
    name: str

    async def create_payment(self, payment: Payment, description: str) -> CreatedPayment: ...

    async def parse_webhook(self, body: bytes, headers: dict[str, str]) -> PaymentEvent: ...
