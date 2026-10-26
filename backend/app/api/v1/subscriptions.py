"""Эндпоинты подписки текущего пользователя."""

from fastapi import APIRouter, Depends, status

from app.api.deps import get_current_user, get_subscription_service
from app.models.user import User
from app.schemas.subscription import SubscriptionRead
from app.services.subscription import SubscriptionService

router = APIRouter(prefix="/subscriptions", tags=["subscriptions"])


@router.get("", response_model=SubscriptionRead)
async def get_sub(
    user: User = Depends(get_current_user),
    service: SubscriptionService = Depends(get_subscription_service),
):
    """Возвращает текущую подписку пользователя из Remnawave.

    Данные запрашиваются из панели при каждом вызове, в нашей БД они не хранятся.

    Raises:
        SubscriptionNotFound: Подписка ещё не создавалась (404).
        RemnawaveError: Панель недоступна (503).
    """
    return await service.get_subscription_info(user)


@router.post("/trial", response_model=SubscriptionRead, status_code=status.HTTP_201_CREATED)
async def activate_trial(
    user: User = Depends(get_current_user),
    service: SubscriptionService = Depends(get_subscription_service),
):
    """Активирует пробный период; доступен каждому пользователю один раз.

    Raises:
        TrialAlreadyUsed: Пробный период уже использован (409).
        RemnawaveError: Панель недоступна (503).
    """
    rw_user = await service.start_trial(user)
    return await service.describe(user, rw_user)
