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
    return await service.get_subscription(user)


@router.post("/trial", response_model=SubscriptionRead, status_code=status.HTTP_201_CREATED)
async def activate_trial(
    user: User = Depends(get_current_user),
    service: SubscriptionService = Depends(get_subscription_service),
):
    return await service.start_trial(user)
