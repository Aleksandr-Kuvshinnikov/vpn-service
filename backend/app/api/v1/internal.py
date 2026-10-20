from fastapi import APIRouter, Depends

from app.api.deps import get_auth_service, verify_service_token
from app.schemas.telegram import TelegramUserCreate, TelegramUserRead
from app.services.auth import AuthService

router = APIRouter(
    prefix="/internal/telegram",
    tags=["internal"],
    dependencies=[Depends(verify_service_token)],
)


@router.post("/users", status_code=200)
async def get_or_create_user(
    data: TelegramUserCreate, auth_service: AuthService = Depends(get_auth_service)
) -> TelegramUserRead:
    user = await auth_service.get_or_create_by_telegram(data.telegram_id)
    tg_user = TelegramUserRead(
        id=user.id,
        telegram_id=user.telegram_id,
        trial_available=user.trial_used_at is None,
        has_remnawave_account=user.remnawave_id is not None,
    )

    return tg_user
