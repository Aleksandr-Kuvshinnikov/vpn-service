from pydantic import BaseModel


class TelegramUserCreate(BaseModel):
    telegram_id: int
    username: str | None = None


class TelegramUserRead(BaseModel):
    """Пользователь бота с флагами для меню.

    Attributes:
        trial_available: Пробный период ещё не использован.
        has_remnawave_account: Есть запись в панели (значит, подписку можно запросить).
        channel_bonus_available: Бонус за подписку на канал ещё не выдавался.
    """

    id: int
    telegram_id: int
    trial_available: bool
    has_remnawave_account: bool
    channel_bonus_available: bool = True


class StatsRead(BaseModel):
    """Сводка для команды /stats в боте (только числа, без персональных данных)."""

    users: int
    bot_users: int
    app_users: int
    trials: int
    channel_bonuses: int
    with_panel_account: int
