"""Inline-клавиатуры бота."""

from aiogram.types import InlineKeyboardMarkup
from aiogram.utils.keyboard import InlineKeyboardBuilder

from tg_bot.backend.schemas import Plan, TelegramUser


def main_menu(user: TelegramUser) -> InlineKeyboardMarkup:
    """Главное меню: набор кнопок зависит от состояния пользователя.

    «Купить» показывается всегда: купить можно и до пробного периода, и после него,
    и для продления. Пробный период и «Моя подписка» появляются по флагам пользователя.

    Args:
        user: Пользователь из бэкенда (флаги trial_available и has_remnawave_account).

    Returns:
        Клавиатура с кнопками в один столбец.
    """
    builder = InlineKeyboardBuilder()

    if user.trial_available:
        builder.button(text="Пробный период", callback_data="trial")

    builder.button(text="💳 Купить", callback_data="buy")

    if user.has_remnawave_account:
        builder.button(text="Моя подписка", callback_data="subscription")

    builder.adjust(1)

    return builder.as_markup()


def plans_menu(plans: list[Plan]) -> InlineKeyboardMarkup:
    """Меню выбора тарифа: по кнопке на каждый тариф.

    Текст кнопки — «1 месяц — 199 ₽», callback_data — «plan:<код>».
    Эти данные (до 64 байт) уходят в Telegram и возвращаются при нажатии.

    Args:
        plans: Тарифы, полученные от бэкенда (BackendClient.get_plans).

    Returns:
        Клавиатура с кнопками тарифов в один столбец.
    """
    builder = InlineKeyboardBuilder()

    for plan in plans:
        builder.button(text=f"{plan.title} — {plan.price_rub} ₽", callback_data=f"plan:{plan.code}")

    builder.adjust(1)

    return builder.as_markup()


def pay_button(url: str) -> InlineKeyboardMarkup:
    """Клавиатура с одной кнопкой-ссылкой «Оплатить».

    Args:
        url: Ссылка на страницу оплаты (confirmation_url из бэкенда).

    Returns:
        Клавиатура с кнопкой, которая открывает ссылку.
    """
    builder = InlineKeyboardBuilder()
    builder.button(text="Оплатить", url=url)
    return builder.as_markup()
