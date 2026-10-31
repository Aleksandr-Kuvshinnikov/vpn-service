from pydantic import BaseModel


class TelegramUserCreate(BaseModel):
    telegram_id: int
    username: str | None = None


class TelegramUserRead(BaseModel):
    id: int
    telegram_id: int
    trial_available: bool
    has_remnawave_account: bool
