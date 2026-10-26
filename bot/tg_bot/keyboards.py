from aiogram.types import InlineKeyboardMarkup
from aiogram.utils.keyboard import InlineKeyboardBuilder

from tg_bot.backend.schemas import TelegramUser


def main_menu(user: TelegramUser) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()

    if user.trial_available:
        builder.button(text="Пробный период", callback_data="trial")

    if user.has_remnawave_account:
        builder.button(text="Моя подписка", callback_data="subscription")

    builder.adjust(1)

    return builder.as_markup()
