"""Публичный каталог тарифов приложения."""

from fastapi import APIRouter, Depends

from app.api.deps import available_payment_methods, get_optional_user, log_client_version
from app.core.config import settings
from app.core.plans import PLANS, Channel, price_kopecks
from app.models.user import User
from app.schemas.app import AppPlanRead, AppPlansRead

router = APIRouter(tags=["app"], dependencies=[Depends(log_client_version)])


@router.get("/plans", response_model=AppPlansRead)
async def list_plans(user: User | None = Depends(get_optional_user)) -> AppPlansRead:
    """Возвращает тарифы с ценами приложения и признак доступности оплаты.

    Токен необязателен. Без него `payments_enabled` считается осторожно: при заданном
    `APP_PAYMENTS_ONLY_FOR` гость не увидит оплату. С токеном признак считается для
    этого пользователя.
    """
    email = user.email if user is not None else None
    return AppPlansRead(
        payments_enabled=settings.app_payments_allowed_for(email),
        payment_methods=available_payment_methods(),
        plans=[
            AppPlanRead(
                code=code,
                title=info.title,
                days=info.days,
                price_rub=price_kopecks(code, Channel.APP) // 100,
            )
            for code, info in PLANS.items()
        ],
    )
