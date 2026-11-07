"""Inline-клавиатуры бота: единое меню-карточка с навигацией."""

from aiogram.types import CopyTextButton, InlineKeyboardMarkup
from aiogram.utils.keyboard import InlineKeyboardBuilder

from tg_bot.backend.schemas import Plan
from tg_bot.callbacks import (
    CB_CONNECT,
    CB_DOCS,
    CB_DOWNLOAD,
    CB_HELP,
    CB_KEY,
    CB_MENU,
    CB_MY_SUB,
    CB_PAY_METHOD_PREFIX,
    CB_PLAN_PREFIX,
    CB_PLANS,
    CB_REFRESH_SUB,
    CB_RESET,
    CB_RESET_YES,
    CB_TRIAL,
)
from tg_bot.texts import (
    APPS_PAGE_URL,
    BTN_BACK,
    BTN_CONNECT,
    BTN_COPY_KEY,
    BTN_DL_ANDROID,
    BTN_DL_APK,
    BTN_DL_APPS,
    BTN_DL_IOS,
    BTN_DL_SITE,
    BTN_DL_WINDOWS,
    BTN_DOCS,
    BTN_DOWNLOAD,
    BTN_HELP,
    BTN_MY_KEY,
    BTN_MY_SUB,
    BTN_NO,
    BTN_OFFER,
    BTN_PAY,
    BTN_PLANS,
    BTN_PRIVACY,
    BTN_REFRESH,
    BTN_RENEW,
    BTN_RESET,
    BTN_TRIAL,
    BTN_YES,
    HAPP_ANDROID_APK_URL,
    HAPP_ANDROID_URL,
    HAPP_IOS_URL,
    HAPP_SITE_URL,
    HAPP_WINDOWS_URL,
    PAY_METHOD_BUTTONS,
)

# Telegram принимает в кнопке copy_text не больше 256 символов.
COPY_TEXT_MAX_LEN = 256


def main_menu(
    trial_available: bool, docs_available: bool = False
) -> InlineKeyboardMarkup:
    """Главное меню под карточкой: навигация по разделам.

    Если пробный период ещё доступен, «Попробовать бесплатно» идёт первой кнопкой.
    Остальное постоянно: «Подключиться», затем «Моя подписка» и «Тарифы» в один ряд,
    затем «Помощь» и (если заданы ссылки) «Документы» в один ряд.

    Args:
        trial_available: Пробный период ещё не использован.
        docs_available: Задана хотя бы одна ссылка на документ: показать «Документы».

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

    if docs_available:
        builder.button(text=BTN_DOCS, callback_data=CB_DOCS)
        sizes += [1, 2, 2]
    else:
        sizes += [1, 2, 1]

    builder.adjust(*sizes)
    return builder.as_markup()


def docs_menu(offer_url: str | None, privacy_url: str | None) -> InlineKeyboardMarkup:
    """Экран «Документы»: кнопки-ссылки на заданные документы и «Назад».

    Args:
        offer_url: Ссылка на пользовательское соглашение или None.
        privacy_url: Ссылка на политику конфиденциальности или None.

    Returns:
        Inline-клавиатура в один столбец; кнопки без ссылки пропускаются.
    """
    builder = InlineKeyboardBuilder()

    if offer_url:
        builder.button(text=BTN_OFFER, url=offer_url)

    if privacy_url:
        builder.button(text=BTN_PRIVACY, url=privacy_url)

    builder.button(text=BTN_BACK, callback_data=CB_MENU)
    builder.adjust(1)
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


def key_menu(subscription_url: str) -> InlineKeyboardMarkup:
    """Кнопки экрана «Мой ключ»: скопировать ключ, скачать Happ и вернуться в меню.

    Args:
        subscription_url: Ссылка подписки; копируется в буфер кнопкой `copy_text`.
            Telegram принимает до 256 символов, при превышении кнопки копирования нет.

    Returns:
        Кнопка копирования отдельным рядом (если ссылка влезает) и ряд из двух кнопок.
    """
    builder = InlineKeyboardBuilder()
    rows = [2]
    if len(subscription_url) <= COPY_TEXT_MAX_LEN:
        builder.button(
            text=BTN_COPY_KEY, copy_text=CopyTextButton(text=subscription_url)
        )
        rows.insert(0, 1)
    builder.button(text=BTN_DOWNLOAD, callback_data=CB_DOWNLOAD)
    builder.button(text=BTN_BACK, callback_data=CB_MENU)
    builder.adjust(*rows)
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
    builder.button(text=BTN_DL_APPS, url=APPS_PAGE_URL)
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


def pay_method_menu(plan_code: str, methods: list[str]) -> InlineKeyboardMarkup:
    """Выбор способа оплаты: по кнопке на способ (СБП первым) и «Назад» к тарифам.

    callback_data — «paym:<способ>:<код тарифа>». Неизвестные способы пропускаются.

    Args:
        plan_code: Код выбранного тарифа.
        methods: Способы оплаты из каталога бэкенда в нужном порядке.

    Returns:
        Inline-клавиатура в один столбец.
    """
    builder = InlineKeyboardBuilder()
    for method in methods:
        if method in PAY_METHOD_BUTTONS:
            builder.button(
                text=PAY_METHOD_BUTTONS[method],
                callback_data=f"{CB_PAY_METHOD_PREFIX}{method}:{plan_code}",
            )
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
            text=f"{plan.title} — {plan.price_rub} ₽",
            callback_data=f"{CB_PLAN_PREFIX}{plan.code}",
        )

    builder.button(text=BTN_BACK, callback_data=CB_MENU)
    builder.adjust(1)

    return builder.as_markup()
