"""Публичные эндпоинты оплаты: вебхук платёжки."""

from fastapi import APIRouter, Depends, Request

from app.api.deps import get_payment_service
from app.services.payment import PaymentService

# Без verify_service_token: платёжка не знает наш служебный токен.
# Защита здесь — проверка подписи вебхука внутри провайдера (parse_webhook).
router = APIRouter(prefix="/payments", tags=["payments"])


@router.post("/webhook")
async def payment_webhook(
    request: Request,
    service: PaymentService = Depends(get_payment_service),
) -> dict[str, bool]:
    """Принимает вебхук платёжки о смене статуса платежа.

    Тело читается «сырым» (bytes), а не через схему: подпись настоящей платёжки
    считается по точным байтам, любая пере-сериализация её сломает.
    Ответ 200 означает «получили и обработали» (в том числе повтор или
    неизвестный платёж): платёжка тогда не будет присылать вебхук снова.
    Невалидный вебхук даёт 400, сбой продления подписки — 503, и платёжка повторит запрос.

    Returns:
        {"ok": true}.
    """
    body = await request.body()
    await service.handle_webhook(body, dict(request.headers))
    return {"ok": True}
