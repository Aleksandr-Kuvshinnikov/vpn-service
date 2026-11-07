"""Эндпоинты текущего пользователя приложения: профиль, подписка, пробный период, оплата."""

from fastapi import APIRouter, Depends, Request, status

from app.api.deps import (
    get_client_ip,
    get_current_user,
    get_payment_service,
    get_subscription_service,
    log_client_version,
    require_app_payments_enabled,
)
from app.core.exceptions import SubscriptionNotFound
from app.core.plans import Channel
from app.models.user import User
from app.schemas.app import AppPaymentCreated, AppSubscriptionRead, DeviceRead, MeRead
from app.schemas.payment import PaymentCreate
from app.services.payment import PaymentService
from app.services.subscription import SubscriptionInfo, SubscriptionService

router = APIRouter(prefix="/me", tags=["app"], dependencies=[Depends(log_client_version)])


def to_subscription(info: SubscriptionInfo) -> AppSubscriptionRead:
    """Превращает подписку из сервиса в ответ приложения.

    Args:
        info: Подписка с устройствами, остатком дней и названием тарифа.

    Returns:
        Ответ; `active` — статус ACTIVE и срок не вышел (так же считает бот).
    """
    return AppSubscriptionRead(
        active=info.status == "ACTIVE" and info.days_left > 0,
        status=info.status,
        expire_at=info.expire_at,
        days_left=info.days_left,
        subscription_url=info.subscription_url,
        devices_used=info.devices_used,
        device_limit=info.device_limit,
        plan_title=info.plan_title,
    )


@router.get("", response_model=MeRead)
async def get_me(user: User = Depends(get_current_user)) -> MeRead:
    """Возвращает профиль: почту и признак доступного пробного периода."""
    return MeRead(id=user.id, email=user.email or "", trial_available=user.trial_used_at is None)


@router.get("/subscription", response_model=AppSubscriptionRead)
async def get_subscription(
    user: User = Depends(get_current_user),
    service: SubscriptionService = Depends(get_subscription_service),
) -> AppSubscriptionRead:
    """Возвращает подписку из Remnawave.

    Если подписки ещё не было, отвечает 200 с `active=false` и пустыми полями (не 404):
    приложению так проще показать экран «Подключите подписку».

    Raises:
        RemnawaveError: Панель недоступна (503).
    """
    try:
        return to_subscription(await service.get_subscription_info(user))
    except SubscriptionNotFound:
        return AppSubscriptionRead(active=False)


@router.post("/trial", response_model=AppSubscriptionRead, status_code=status.HTTP_201_CREATED)
async def start_trial(
    user: User = Depends(get_current_user),
    service: SubscriptionService = Depends(get_subscription_service),
) -> AppSubscriptionRead:
    """Активирует пробный период; доступен один раз на пользователя.

    Raises:
        TrialAlreadyUsed: Пробный период уже использован (409).
        RemnawaveError: Панель недоступна (503).
    """
    rw_user = await service.start_trial(user)
    return to_subscription(await service.describe(user, rw_user))


@router.get("/devices", response_model=list[DeviceRead])
async def list_devices(
    user: User = Depends(get_current_user),
    service: SubscriptionService = Depends(get_subscription_service),
) -> list[DeviceRead]:
    """Возвращает устройства пользователя: модель, ОС, дату подключения.

    Без подписки отвечает пустым списком.

    Raises:
        RemnawaveError: Панель недоступна (503).
    """
    return [
        DeviceRead(
            id=d.hwid,
            model=d.device_model,
            os=" ".join(p for p in (d.platform, d.os_version) if p) or None,
            created_at=d.created_at,
        )
        for d in await service.list_devices(user)
    ]


@router.delete("/devices/{hwid}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_device(
    hwid: str,
    user: User = Depends(get_current_user),
    service: SubscriptionService = Depends(get_subscription_service),
) -> None:
    """Удаляет одно устройство пользователя; чужие HWID не принимаются.

    Raises:
        DeviceNotFound: У пользователя нет такого устройства (404).
        RemnawaveError: Панель недоступна (503).
    """
    await service.delete_device(user, hwid)


@router.post("/devices/reset", status_code=status.HTTP_204_NO_CONTENT)
async def reset_devices(
    user: User = Depends(get_current_user),
    service: SubscriptionService = Depends(get_subscription_service),
) -> None:
    """Отключает все устройства; подписка и срок не меняются.

    Raises:
        SubscriptionNotFound: Подписки ещё не было (404).
        RemnawaveError: Панель недоступна (503).
    """
    await service.reset_devices(user)


@router.post(
    "/payments",
    response_model=AppPaymentCreated,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_app_payments_enabled)],
)
async def create_payment(
    request: Request,
    body: PaymentCreate,
    user: User = Depends(get_current_user),
    service: PaymentService = Depends(get_payment_service),
) -> AppPaymentCreated:
    """Создаёт платёж за тариф по ценам приложения и возвращает ссылку на оплату.

    Канал оплаты (`app`) определяется этим эндпоинтом, цену клиент не передаёт.
    Подписка продлевается только после вебхука об оплате. Если оплата выключена или
    недоступна этому пользователю (`APP_PAYMENTS_ONLY_FOR`) — 503.

    Raises:
        PaymentProviderError: Платёжка не создала платёж (502).
    """
    url = await service.create_payment(
        user=user,
        plan=body.plan,
        channel=Channel.APP,
        method=body.method,
        client_ip=get_client_ip(request),
    )
    return AppPaymentCreated(pay_url=url)
