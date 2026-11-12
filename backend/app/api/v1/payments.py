"""Публичные эндпоинты оплаты: вебхук платёжки."""

import logging
from functools import lru_cache
from pathlib import Path

from fastapi import APIRouter, BackgroundTasks, Depends, Request
from fastapi.responses import PlainTextResponse, Response

from app.api.deps import (
    get_client_ip,
    get_telegram_client,
    get_webhook_payment_service,
    get_webhook_provider,
)
from app.integrations.payments.base import PaymentProvider
from app.integrations.payments.freekassa import CLIENT_IP_HEADER
from app.integrations.telegram.client import TelegramClient
from app.services.payment import PaidPayment, PaymentService

logger = logging.getLogger(__name__)

# Без verify_service_token: платёжка не знает наш служебный токен.
# Защита здесь — проверка подписи вебхука внутри провайдера (parse_webhook).
router = APIRouter(prefix="/payments", tags=["payments"])

# Telegram принимает в кнопке copy_text не больше 256 символов.
COPY_TEXT_MAX_LEN = 256


async def notify_payment_received(telegram: TelegramClient, paid: PaidPayment) -> None:
    """Сообщает пользователю в Telegram, что оплата получена.

    Запускается фоновой задачей уже ПОСЛЕ ответа платёжке и после commit в БД.
    Любая ошибка отправки только пишется в лог: деньги приняты, подписка выдана,
    платёжке нужно ответить 200 в любом случае, иначе она начнёт слать вебхук заново.
    Пользователю без telegram_id (пришёл с сайта) ничего не отправляется.

    Args:
        telegram: Клиент Telegram Bot API.
        paid: Данные оплаты: кому и до какой даты действует подписка.
    """
    if paid.telegram_id is None:
        return

    text = f"✅ <b>Оплата получена</b>\n\nПодписка активна до {paid.expire_at:%d.%m.%Y}."
    rows: list[list[dict]] = []
    if len(paid.subscription_url) <= COPY_TEXT_MAX_LEN:
        rows.append(
            [
                {
                    "text": "📋 Скопировать ключ",
                    "copy_text": {"text": paid.subscription_url},
                    "style": "primary",
                }
            ]
        )
    rows.append(
        [
            {"text": "🔑 Мой ключ", "callback_data": "key"},
            {"text": "📲 Как подключить", "callback_data": "howto"},
        ]
    )
    reply_markup = {"inline_keyboard": rows}

    try:
        banner = _paid_banner()
        if banner is not None:
            await telegram.send_photo(paid.telegram_id, banner, text, reply_markup, "paid.png")
        else:
            await telegram.send_message(paid.telegram_id, text, reply_markup)
    except Exception as e:  # любая ошибка: уведомление не должно ничего ломать
        logger.warning("Payment notification to %s failed: %s", paid.telegram_id, e)


PAID_BANNER = Path(__file__).resolve().parents[2] / "assets" / "paid.png"


@lru_cache(maxsize=1)
def _paid_banner() -> bytes | None:
    """Баннер «Оплата получена» (тот же, что в боте); None, если файла нет."""
    try:
        return PAID_BANNER.read_bytes()
    except OSError:
        return None


@router.post("/webhook/{provider}", response_model=None)
async def payment_webhook(
    request: Request,
    background: BackgroundTasks,
    provider: PaymentProvider = Depends(get_webhook_provider),
    service: PaymentService = Depends(get_webhook_payment_service),
    telegram: TelegramClient = Depends(get_telegram_client),
) -> Response | dict[str, bool]:
    """Принимает вебхук платёжки о смене статуса платежа.

    Платёжка определяется по имени в адресе (`/webhook/{provider}`), а не по настройке
    `payment_provider`: после смены платёжки вебхуки по старым платежам продолжают
    приходить на прежний адрес и разбираются прежней платёжкой. Неизвестное имя — 404.

    Тело читается «сырым» (bytes), а не через схему: подпись настоящей платёжки
    считается по точным байтам, любая пере-сериализация её сломает.
    Ответ 200 означает «получили и обработали» (в том числе повтор или
    неизвестный платёж): платёжка тогда не будет присылать вебхук снова.
    Невалидный вебхук даёт 400, сбой продления подписки — 503, и платёжка повторит запрос.
    Если платёжка проверила вебхук, но менять в платеже нечего (промежуточное, тестовое
    или неизвестное событие — `parse_webhook` вернул None), сразу отвечаем 200 и в сервис
    не идём: БД и панель не трогаются.
    Если платёж только что оплачен, уведомление в Telegram уходит фоновой задачей
    после ответа, чтобы медленный Telegram не задерживал ответ платёжке.

    IP клиента (после Caddy и uvicorn `--proxy-headers`) передаётся платёжке в служебном заголовке
    `x-client-ip`: платёжки с проверкой адресов отправителя (FreeKassa) сверяют его со списком.
    Присланный клиентом заголовок с таким именем затирается.

    Returns:
        {"ok": true} или, если платёжка требует свой текст (`ack_body`, у FreeKassa `YES`),
        этот текст как text/plain.
    """
    body = await request.body()
    headers = dict(request.headers)
    headers[CLIENT_IP_HEADER] = get_client_ip(request)
    event = await provider.parse_webhook(body, headers)
    ack_body = getattr(provider, "ack_body", None)

    def ack() -> Response | dict[str, bool]:
        return PlainTextResponse(ack_body) if ack_body else {"ok": True}

    if event is None:
        return ack()

    paid = await service.handle_event(event)
    if paid is not None:
        background.add_task(notify_payment_received, telegram, paid)
    return ack()
