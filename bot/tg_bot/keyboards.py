"""Клавиатуры бота: inline-кнопки под сообщениями (единое меню) и прежнее нижнее меню."""

from aiogram.types import InlineKeyboardMarkup, ReplyKeyboardMarkup
from aiogram.utils.keyboard import InlineKeyboardBuilder, ReplyKeyboardBuilder

from tg_bot.backend.schemas import Plan, TelegramUser
from tg_bot.callbacks import (
    CB_CONNECT,
    CB_DOWNLOAD,
    CB_HELP,
    CB_KEY,
    CB_MENU,
    CB_MY_SUB,
    CB_PLAN_PREFIX,
    CB_PLANS,
    CB_REFRESH_SUB,
    CB_RESET,
    CB_RESET_YES,
    CB_TRIAL,
)
from tg_bot.texts import (
    BTN_BACK,
    BTN_CONNECT,
    BTN_DL_ANDROID,
    BTN_DL_APK,
    BTN_DL_IOS,
    BTN_DL_SITE,
    BTN_DL_WINDOWS,
    BTN_DOWNLOAD,
    BTN_HELP,
    BTN_HOWTO,
    BTN_MY_KEY,
    BTN_MY_SUB,
    BTN_NO,
    BTN_PAY,
    BTN_PLANS,
    BTN_REFRESH,
    BTN_RENEW,
    BTN_RESET,
    BTN_SUBSCRIPTION,
    BTN_SUPPORT,
    BTN_TRIAL,
    BTN_YES,
    HAPP_ANDROID_APK_URL,
    HAPP_ANDROID_URL,
    HAPP_IOS_URL,
    HAPP_SITE_URL,
    HAPP_WINDOWS_URL,
)


def main_menu(trial_available: bool) -> InlineKeyboardMarkup:
    """Главное меню под карточкой: навигация по разделам.

    Если пробный период ещё доступен, «Попробовать бесплатно» идёт первой кнопкой.
    Остальное постоянно: «Подключиться», затем «Моя подписка» и «Тарифы» в один ряд,
    затем «Помощь».

    Args:
        trial_available: Пробный период ещё не использован.

    Returns:
        Inline-клавиатура главного меню.
    """
    builder = InlineKeyboardBuilder()
    sizes: list[int] = []

    if trial_available:
        builder.button(text=BTN_TRIAL, callback_data=CB_TRIAL)
        sizes.append(1)

    builder.button(text=BTN_CONNECT, callback_data=CB_CONNECT)
    builder.button(text=BTN_MY_SUB, callback_data=CB_MY_SUB)
    builder.button(text=BTN_PLANS, callback_data=CB_PLANS)
    builder.button(text=BTN_HELP, callback_data=CB_HELP)
    sizes += [1, 2, 1]

    builder.adjust(*sizes)
    return builder.as_markup()


def subscription_menu() -> InlineKeyboardMarkup:
    """Кнопки экрана «Моя подписка».

    Returns:
        Ряды: «Мой ключ» и «Продлить»; «Отключить все устройства»; «Назад» и «Обновить».
    """
    builder = InlineKeyboardBuilder()
    builder.button(text=BTN_MY_KEY, callback_data=CB_KEY)
    builder.button(text=BTN_RENEW, callback_data=CB_PLANS)
    builder.button(text=BTN_RESET, callback_data=CB_RESET)
    builder.button(text=BTN_BACK, callback_data=CB_MENU)
    builder.button(text=BTN_REFRESH, callback_data=CB_REFRESH_SUB)
    builder.adjust(2, 1, 2)
    return builder.as_markup()


def key_menu() -> InlineKeyboardMarkup:
    """Кнопки экрана «Мой ключ»: скачать Happ и вернуться в меню.

    Returns:
        Один ряд из двух кнопок.
    """
    builder = InlineKeyboardBuilder()
    builder.button(text=BTN_DOWNLOAD, callback_data=CB_DOWNLOAD)
    builder.button(text=BTN_BACK, callback_data=CB_MENU)
    builder.adjust(2)
    return builder.as_markup()


def download_menu() -> InlineKeyboardMarkup:
    """Ссылки на скачивание Happ по платформам и возврат на экран «Мой ключ».

    Returns:
        Кнопки-ссылки в один столбец и «Назад».
    """
    builder = InlineKeyboardBuilder()
    builder.button(text=BTN_DL_IOS, url=HAPP_IOS_URL)
    builder.button(text=BTN_DL_ANDROID, url=HAPP_ANDROID_URL)
    builder.button(text=BTN_DL_APK, url=HAPP_ANDROID_APK_URL)
    builder.button(text=BTN_DL_WINDOWS, url=HAPP_WINDOWS_URL)
    builder.button(text=BTN_DL_SITE, url=HAPP_SITE_URL)
    builder.button(text=BTN_BACK, callback_data=CB_KEY)
    builder.adjust(1)
    return builder.as_markup()


def no_subscription_menu(trial_available: bool) -> InlineKeyboardMarkup:
    """Кнопки экрана для пользователя без подписки: триал (если доступен), тарифы, назад.

    Args:
        trial_available: Пробный период ещё не использован.

    Returns:
        Inline-клавиатура в один столбец.
    """
    builder = InlineKeyboardBuilder()

    if trial_available:
        builder.button(text=BTN_TRIAL, callback_data=CB_TRIAL)

    builder.button(text=BTN_PLANS, callback_data=CB_PLANS)
    builder.button(text=BTN_BACK, callback_data=CB_MENU)
    builder.adjust(1)
    return builder.as_markup()


def reset_confirm_menu() -> InlineKeyboardMarkup:
    """Подтверждение отключения всех устройств: «Да» и «Нет» в одном ряду.

    Returns:
        Inline-клавиатура с двумя кнопками.
    """
    builder = InlineKeyboardBuilder()
    builder.button(text=BTN_YES, callback_data=CB_RESET_YES)
    builder.button(text=BTN_NO, callback_data=CB_MY_SUB)
    builder.adjust(2)
    return builder.as_markup()


def back_menu() -> InlineKeyboardMarkup:
    """Одна кнопка «Назад» в главное меню (экран помощи, ошибки).

    Returns:
        Inline-клавиатура из одной кнопки.
    """
    builder = InlineKeyboardBuilder()
    builder.button(text=BTN_BACK, callback_data=CB_MENU)
    return builder.as_markup()


def pay_menu(url: str) -> InlineKeyboardMarkup:
    """Экран оплаты: кнопка-ссылка «Оплатить» и возврат к тарифам.

    Args:
        url: Ссылка на страницу оплаты (confirmation_url из бэкенда).

    Returns:
        Inline-клавиатура: «Оплатить» (ссылка) и «Назад» к списку тарифов.
    """
    builder = InlineKeyboardBuilder()
    builder.button(text=BTN_PAY, url=url)
    builder.button(text=BTN_BACK, callback_data=CB_PLANS)
    builder.adjust(1)
    return builder.as_markup()


def plans_menu(plans: list[Plan]) -> InlineKeyboardMarkup:
    """Меню выбора тарифа: по кнопке на каждый тариф и «Назад» в главное меню.

    Текст кнопки — «1 месяц — 199 ₽», callback_data — «plan:<код>».
    Эти данные (до 64 байт) уходят в Telegram и возвращаются при нажатии.

    Args:
        plans: Тарифы, полученные от бэкенда (BackendClient.get_plans).

    Returns:
        Клавиатура с кнопками тарифов в один столбец.
    """
    builder = InlineKeyboardBuilder()

    for plan in plans:
        builder.button(
            text=f"{plan.title} — {plan.price_rub} ₽", callback_data=f"{CB_PLAN_PREFIX}{plan.code}"
        )

    builder.button(text=BTN_BACK, callback_data=CB_MENU)
    builder.adjust(1)

    return builder.as_markup()


# ── Прежние клавиатуры: убираются вместе с переходом хендлеров на единое меню ──


def reply_menu() -> ReplyKeyboardMarkup:
    """Прежнее постоянное нижнее меню из четырёх кнопок, по две в ряд."""
    builder = ReplyKeyboardBuilder()
    builder.button(text=BTN_SUBSCRIPTION)
    builder.button(text=BTN_PLANS)
    builder.button(text=BTN_HOWTO)
    builder.button(text=BTN_SUPPORT)
    builder.adjust(2, 2)
    return builder.as_markup(resize_keyboard=True, is_persistent=True)


def welcome_menu(user: TelegramUser) -> InlineKeyboardMarkup:
    """Прежняя кнопка под приветствием: «Попробовать бесплатно», пока триал не использован."""
    builder = InlineKeyboardBuilder()

    if user.trial_available:
        builder.button(text=BTN_TRIAL, callback_data=CB_TRIAL)

    return builder.as_markup()


def pay_button(url: str) -> InlineKeyboardMarkup:
    """Прежняя клавиатура с одной кнопкой-ссылкой «Оплатить»."""
    builder = InlineKeyboardBuilder()
    builder.button(text=BTN_PAY, url=url)
    return builder.as_markup()
