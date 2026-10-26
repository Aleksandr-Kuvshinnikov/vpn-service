from pydantic import BaseModel

from app.core.plans import Plan


class PaymentCreate(BaseModel):
    plan: Plan  # бот присылает {"plan": "1m"}


class PaymentCreated(BaseModel):
    confirmation_url: str  # бэкенд отвечает ссылкой
