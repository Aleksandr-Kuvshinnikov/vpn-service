from fastapi import APIRouter, Depends

from app.api.deps import get_current_user
from app.models.user import User
from app.schemas.auth import UserRead

router = APIRouter(prefix="/users", tags=["user"])


@router.get("/me", response_model=UserRead)
async def return_current_user(user: User = Depends(get_current_user)) -> User:
    return user
