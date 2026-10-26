"""Клавиатуры бота: постоянное нижнее меню (reply) и inline-кнопки под сообщениями."""

from aiogram.types import InlineKeyboardMarkup, ReplyKeyboardMarkup
from aiogram.utils.keyboard import InlineKeyboardBuilder, ReplyKeyboardBuilder

from tg_bot.backend.schemas import Plan, TelegramUser
from tg_bot.texts import BTN_HOWTO, BTN_PLANS, BTN_SUBSCRIPTION, BTN_SUPPORT


def reply_menu() -> ReplyKeyboardMarkup:
    """Постоянное нижнее меню из четырёх кнопок, по две в ряд.

    Нажатие на такую кнопку приходит боту обычным сообщением с текстом кнопки,
    поэтому хендлеры ловят его по `F.text == BTN_...` (те же константы из texts.py).
    `resize_keyboard` делает кнопки компактными, `is_persistent` оставляет клавиатуру
    на экране, пока пользователь сам её не скроет.

    Returns:
        Клавиатура: «Моя подписка» и «Тарифы» в первом ряду, «Как подключить» и
        «Поддержка» во втором.
    """
    builder = ReplyKeyboardBuilder()
    builder.button(text=BTN_SUBSCRIPTION)
    builder.button(text=BTN_PLANS)
    builder.button(text=BTN_HOWTO)
    builder.button(text=BTN_SUPPORT)
    builder.adjust(2, 2)
    return builder.as_markup(resize_keyboard=True, is_persistent=True)


def welcome_menu(user: TelegramUser) -> InlineKeyboardMarkup:
    """Кнопка под приветствием: «Попробовать бесплатно», пока триал не использован.

    Args:
        user: Пользователь из бэкенда (флаг trial_available).

    Returns:
        Inline-клавиатура с кнопкой триала; пустая, если пробный период уже был.
    """
    builder = InlineKeyboardBuilder()

    if user.trial_available:
        builder.button(text="🎁 Попробовать бесплатно", callback_data="trial")

    return builder.as_markup()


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
