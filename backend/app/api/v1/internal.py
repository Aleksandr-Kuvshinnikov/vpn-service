from fastapi import APIRouter, Depends
from starlette import status

from app.api.deps import (
    available_payment_methods,
    get_auth_service,
    get_payment_service,
    get_subscription_service,
    get_telegram_user,
    get_user_repository,
    require_payments_enabled,
    verify_service_token,
)
from app.core.config import settings
from app.core.plans import PLANS
from app.models.user import User
from app.repositories.user import UserRepository
from app.schemas.payment import PaymentCreate, PaymentCreated, PlanRead, PlansRead
from app.schemas.subscription import SubscriptionRead
from app.schemas.telegram import StatsRead, TelegramUserCreate, TelegramUserRead
from app.services.auth import AuthService
from app.services.payment import PaymentService
from app.services.subscription import SubscriptionService

router = APIRouter(
    prefix="/internal/telegram",
    tags=["internal"],
    dependencies=[Depends(verify_service_token)],
)


@router.get("/plans")
async def list_plans(tg_id: int | None = None) -> PlansRead:
    """Возвращает тарифы с ценами и признак `payments_enabled` для экрана «Тарифы» в боте.

    Вызывается ботом по кнопке «Тарифы», чтобы цены хранились только в бэкенде
    (`PLANS`). Цена отдаётся в целых рублях: копейки в тарифах не предусмотрены.
    Если оплата выключена или недоступна этому пользователю, бот показывает цены без
    кнопок оплаты. Пока оплата проверяется на узком круге (`payments_only_for`), признак
    зависит от `tg_id` из запроса; без `tg_id` при непустом списке он ложный.

    Args:
        tg_id: Telegram ID пользователя, которому показывают тарифы (query-параметр).
    """
    return PlansRead(
        payments_enabled=settings.payments_allowed_for(tg_id),
        payment_methods=available_payment_methods(),
        plans=[
            PlanRead(
                code=code, title=info.title, days=info.days, price_rub=info.price_kopecks // 100
            )
            for code, info in PLANS.items()
        ],
    )


@router.post("/users", status_code=200)
async def get_or_create_user(
    data: TelegramUserCreate, auth_service: AuthService = Depends(get_auth_service)
) -> TelegramUserRead:
    user = await auth_service.get_or_create_by_telegram(data.telegram_id, data.username)
    tg_user = TelegramUserRead(
        id=user.id,
        telegram_id=user.telegram_id,
        trial_available=user.trial_used_at is None,
        has_remnawave_account=user.remnawave_id is not None,
        channel_bonus_available=user.channel_bonus_at is None,
    )

    return tg_user


@router.get("/stats")
async def stats(repo: UserRepository = Depends(get_user_repository)) -> StatsRead:
    """Сводка по пользователям для команды /stats в боте: только счётчики."""
    return StatsRead(**await repo.count_stats())


@router.post(
    "/{tg_id}/channel-bonus", response_model=SubscriptionRead, status_code=status.HTTP_201_CREATED
)
async def grant_channel_bonus(
    user: User = Depends(get_telegram_user),
    service: SubscriptionService = Depends(get_subscription_service),
):
    """Выдаёт бонус за подписку на канал (+N дней, один раз на пользователя).

    Подписку на канал бот уже проверил через getChatMember. Повторный вызов — 409.
    """
    rw_user = await service.grant_channel_bonus(user)
    return await service.describe(user, rw_user)


@router.post("/{tg_id}/trial", response_model=SubscriptionRead, status_code=status.HTTP_201_CREATED)
async def start_trial_sub(
    user: User = Depends(get_telegram_user),
    service: SubscriptionService = Depends(get_subscription_service),
):
    """Выдаёт пробный период пользователю бота.

    Вызывается ботом по кнопке «Попробовать бесплатно». Повторный вызов вернёт 409.
    """

    rw_user = await service.start_trial(user)
    return await service.describe(user, rw_user)


@router.get("/{tg_id}/subscription", response_model=SubscriptionRead)
async def status_of_sub(
    user: User = Depends(get_telegram_user),
    service: SubscriptionService = Depends(get_subscription_service),
):
    """Возвращает текущую подписку пользователя бота.

    Вызывается ботом по кнопке «Моя подписка». Данные берутся из Remnawave, к ним
    добавляются устройства, остаток дней и название тарифа.
    Если аккаунта в панели ещё нет — 404.
    """

    return await service.get_subscription_info(user)


@router.post("/{tg_id}/devices/reset", status_code=status.HTTP_204_NO_CONTENT)
async def reset_devices(
    user: User = Depends(get_telegram_user),
    service: SubscriptionService = Depends(get_subscription_service),
) -> None:
    """Отключает все устройства пользователя бота.

    Вызывается ботом по кнопке «Отключить все устройства» после подтверждения.
    Подписка и срок не меняются. Если аккаунта в панели ещё нет — 404.
    """
    await service.reset_devices(user)


@router.post(
    "/{tg_id}/payments",
    response_model=PaymentCreated,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_payments_enabled)],
)
async def create_new_payment(
    body: PaymentCreate,
    user: User = Depends(get_telegram_user),
    service: PaymentService = Depends(get_payment_service),
):
    """Создаёт платёж за тариф и возвращает ссылку на оплату.

    Вызывается ботом, когда пользователь выбрал тариф. Подписка здесь не продлевается —
    только после вебхука об оплате. Неизвестный тариф отсекается схемой (422).
    Пример тела запроса: {"plan": "1m", "method": "sbp"} (method необязателен);
    заголовок X-Service-Token обязателен.
    Если оплата выключена (`payments_enabled=false`) или недоступна этому пользователю
    (`payments_only_for`) — 503.
    """

    url = await service.create_payment(user=user, plan=body.plan, method=body.method)
    return PaymentCreated(confirmation_url=url)
