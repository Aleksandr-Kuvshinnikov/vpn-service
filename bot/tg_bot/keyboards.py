"""Inline-клавиатуры бота.

Раскладка одна на все экраны: главное действие — широкой кнопкой сверху (синяя, `primary`),
второстепенные — по две в ряд, «Назад» последней. Зелёная (`success`) — «Оплатить» и
пробный период, красная (`danger`) — подтверждение «Отключить все». Цвет кнопок появился в
Bot API 9.4; старые клиенты показывают обычные кнопки.
"""

from aiogram.types import CopyTextButton, InlineKeyboardButton, InlineKeyboardMarkup

from tg_bot.backend.schemas import Plan
from tg_bot.callbacks import (
    CB_BONUS,
    CB_BONUS_CHECK,
    CB_DEVICES,
    CB_DOCS,
    CB_HOWTO,
    CB_HOWTO_PREFIX,
    CB_KEY,
    CB_MENU,
    CB_MY_SUB,
    CB_PAY_FAILED_PREFIX,
    CB_PAY_METHOD_PREFIX,
    CB_PLAN_PREFIX,
    CB_PLANS,
    CB_RESET,
    CB_RESET_YES,
    CB_SUPPORT,
    CB_TRIAL,
)
from tg_bot.texts import (
    APPS_PAGE_URL,
    BTN_ANDROID,
    BTN_BACK,
    BTN_BONUS,
    BTN_CANCEL,
    BTN_CHECK_SUB,
    BTN_CHOOSE_PLAN,
    BTN_COPY_KEY,
    BTN_DEVICES,
    BTN_DL_APK,
    BTN_DL_HAPP,
    BTN_DL_INCY,
    BTN_DOCS,
    BTN_FREE_SLOT,
    BTN_HOWTO,
    BTN_IOS,
    BTN_KEY,
    BTN_NO_APPSTORE,
    BTN_OFFER,
    BTN_OPEN_CHANNEL,
    BTN_PAY,
    BTN_PAY_FAILED,
    BTN_PLANS,
    BTN_PRIVACY,
    BTN_RENEW,
    BTN_RESET_ALL,
    BTN_RESET_CONFIRM,
    BTN_SUB,
    BTN_SUPPORT,
    BTN_TRIAL,
    BTN_WINDOWS,
    BTN_WRITE_SUPPORT,
    HAPP_ANDROID_APK_URL,
    HAPP_ANDROID_URL,
    HAPP_IOS_URL,
    HAPP_WINDOWS_URL,
    INCY_IOS_URL,
    PAY_METHOD_BUTTONS,
)

# Telegram принимает в кнопке copy_text не больше 256 символов.
COPY_TEXT_MAX_LEN = 256

PRIMARY = "primary"
SUCCESS = "success"
DANGER = "danger"

Row = list[InlineKeyboardButton]


def btn(
    text: str,
    *,
    cb: str | None = None,
    url: str | None = None,
    copy: str | None = None,
    style: str | None = None,
) -> InlineKeyboardButton:
    """Кнопка одного из трёх типов: callback, ссылка или копирование текста."""
    return InlineKeyboardButton(
        text=text,
        callback_data=cb,
        url=url,
        copy_text=CopyTextButton(text=copy) if copy is not None else None,
        style=style,
    )


def back(cb: str = CB_MENU) -> Row:
    return [btn(BTN_BACK, cb=cb)]


def markup(*rows: Row) -> InlineKeyboardMarkup:
    """Собирает клавиатуру, пропуская пустые ряды."""
    return InlineKeyboardMarkup(inline_keyboard=[row for row in rows if row])


def main_menu(
    primary: str,
    bonus_available: bool = False,
    docs_available: bool = False,
) -> InlineKeyboardMarkup:
    """Главное меню.

    Args:
        primary: Главная кнопка по состоянию подписки: «key» (активна), «renew» (закончилась),
            «trial» (нет подписки, пробный период доступен), «plan» (нет подписки).
        bonus_available: Показать «+N дней за подписку» (бонус ещё не получен и канал задан).
        docs_available: Задана хотя бы одна ссылка на документ: показать «Документы».
    """
    top = {
        "key": btn(BTN_KEY, cb=CB_KEY, style=PRIMARY),
        "renew": btn(BTN_RENEW, cb=CB_PLANS, style=PRIMARY),
        "trial": btn(BTN_TRIAL, cb=CB_TRIAL, style=SUCCESS),
        "plan": btn(BTN_CHOOSE_PLAN, cb=CB_PLANS, style=PRIMARY),
    }[primary]
    return markup(
        [top],
        [btn(BTN_BONUS, cb=CB_BONUS)] if bonus_available else [],
        [btn(BTN_SUB, cb=CB_MY_SUB), btn(BTN_PLANS, cb=CB_PLANS)],
        [btn(BTN_HOWTO, cb=CB_HOWTO), btn(BTN_SUPPORT, cb=CB_SUPPORT)],
        [btn(BTN_DOCS, cb=CB_DOCS)] if docs_available else [],
    )


def trial_menu() -> InlineKeyboardMarkup:
    """После включения пробного периода: ключ, инструкция, назад."""
    return markup(
        [btn(BTN_KEY, cb=CB_KEY, style=PRIMARY)],
        [btn(BTN_HOWTO, cb=CB_HOWTO), btn(BTN_BACK, cb=CB_MENU)],
    )


def plans_button_menu() -> InlineKeyboardMarkup:
    """«Тарифы» главной кнопкой и «Назад» (пробный период использован, тариф не найден)."""
    return markup([btn(BTN_PLANS, cb=CB_PLANS, style=PRIMARY)], back())


def back_menu(cb: str = CB_MENU) -> InlineKeyboardMarkup:
    """Одна кнопка «Назад»."""
    return markup(back(cb))


def no_subscription_menu(trial_available: bool) -> InlineKeyboardMarkup:
    """Экран «Подписки нет»: пробный период (если доступен), тарифы, назад."""
    if trial_available:
        return markup(
            [btn(BTN_TRIAL, cb=CB_TRIAL, style=SUCCESS)],
            [btn(BTN_PLANS, cb=CB_PLANS), btn(BTN_BACK, cb=CB_MENU)],
        )
    return markup([btn(BTN_PLANS, cb=CB_PLANS, style=PRIMARY)], back())


def plans_menu(plans: list[Plan]) -> InlineKeyboardMarkup:
    """Кнопка на каждый тариф («1 месяц — 120 ₽», callback «plan:<код>») и «Назад»."""
    return markup(
        *[[btn(f"{p.title} — {p.price_rub} ₽", cb=f"{CB_PLAN_PREFIX}{p.code}")] for p in plans],
        back(),
    )


def pay_method_menu(plan_code: str, methods: list[str]) -> InlineKeyboardMarkup:
    """Способы оплаты: первый (СБП) широкой синей кнопкой, остальные по два в ряд.

    callback_data — «paym:<способ>:<код тарифа>». Неизвестные способы пропускаются.
    """
    buttons = [
        btn(PAY_METHOD_BUTTONS[m], cb=f"{CB_PAY_METHOD_PREFIX}{m}:{plan_code}")
        for m in methods
        if m in PAY_METHOD_BUTTONS
    ]
    if buttons:
        buttons[0].style = PRIMARY
    rows: list[Row] = [buttons[:1]] + [buttons[i : i + 2] for i in range(1, len(buttons), 2)]
    return markup(*rows, back(CB_PLANS))


def pay_menu(url: str, plan_code: str) -> InlineKeyboardMarkup:
    """Экран оплаты: «Оплатить» (ссылка), «Не получилось оплатить?», «Назад» к тарифам."""
    return markup(
        [btn(BTN_PAY, url=url, style=SUCCESS)],
        [btn(BTN_PAY_FAILED, cb=f"{CB_PAY_FAILED_PREFIX}{plan_code}")],
        back(CB_PLANS),
    )


def subscription_menu(action: str | None) -> InlineKeyboardMarkup:
    """Экран «Моя подписка».

    Args:
        action: «free_slot» — первой идёт «Освободить место»; иначе первой «Продлить».
    """
    if action == "free_slot":
        return markup(
            [btn(BTN_FREE_SLOT, cb=CB_DEVICES, style=PRIMARY)],
            [btn(BTN_RENEW, cb=CB_PLANS), btn(BTN_KEY, cb=CB_KEY)],
            back(),
        )
    return markup(
        [btn(BTN_RENEW, cb=CB_PLANS, style=PRIMARY)],
        [btn(BTN_KEY, cb=CB_KEY), btn(BTN_DEVICES, cb=CB_DEVICES)],
        back(),
    )


def key_menu(subscription_url: str, action: str | None) -> InlineKeyboardMarkup:
    """Экран «Мой ключ»: копирование (если ссылка влезает в copy_text), кнопка действия
    из предупреждения («Продлить» / «Освободить место»), инструкция и «Назад»."""
    copy_row = (
        [btn(BTN_COPY_KEY, copy=subscription_url, style=PRIMARY)]
        if len(subscription_url) <= COPY_TEXT_MAX_LEN
        else []
    )
    action_row = {
        "renew": [btn(BTN_RENEW, cb=CB_PLANS)],
        "free_slot": [btn(BTN_FREE_SLOT, cb=CB_DEVICES)],
    }.get(action or "", [])
    return markup(copy_row, action_row, [btn(BTN_HOWTO, cb=CB_HOWTO), btn(BTN_BACK, cb=CB_MENU)])


def howto_menu() -> InlineKeyboardMarkup:
    """Выбор платформы."""
    return markup(
        [
            btn(BTN_ANDROID, cb=f"{CB_HOWTO_PREFIX}android"),
            btn(BTN_IOS, cb=f"{CB_HOWTO_PREFIX}ios"),
        ],
        [btn(BTN_WINDOWS, cb=f"{CB_HOWTO_PREFIX}windows")],
        back(),
    )


def howto_platform_menu(platform: str) -> InlineKeyboardMarkup:
    """Ссылки на приложение для платформы и возврат к выбору платформы."""
    second: Row = {
        "android": [btn(BTN_DL_APK, url=HAPP_ANDROID_APK_URL), btn(BTN_KEY, cb=CB_KEY)],
        "ios": [btn(BTN_DL_INCY, url=INCY_IOS_URL), btn(BTN_NO_APPSTORE, url=APPS_PAGE_URL)],
        "windows": [btn(BTN_KEY, cb=CB_KEY)],
    }[platform]
    store = {"android": HAPP_ANDROID_URL, "ios": HAPP_IOS_URL, "windows": HAPP_WINDOWS_URL}
    return markup([btn(BTN_DL_HAPP, url=store[platform], style=PRIMARY)], second, back(CB_HOWTO))


def devices_menu() -> InlineKeyboardMarkup:
    """Экран «Устройства»: «Отключить все» и «Назад» к подписке."""
    return markup([btn(BTN_RESET_ALL, cb=CB_RESET)], back(CB_MY_SUB))


def reset_confirm_menu() -> InlineKeyboardMarkup:
    """Подтверждение: красная «Отключить» и «Отмена»."""
    return markup(
        [btn(BTN_RESET_CONFIRM, cb=CB_RESET_YES, style=DANGER), btn(BTN_CANCEL, cb=CB_DEVICES)]
    )


def support_url(contact: str) -> str | None:
    """Ссылка для кнопки «Написать в поддержку»: «@ник» → t.me, адрес — как есть."""
    if contact.startswith("@"):
        return f"https://t.me/{contact[1:]}"
    if contact.startswith("https://") or contact.startswith("tg://"):
        return contact
    return None


def support_menu(contact: str) -> InlineKeyboardMarkup:
    """Экран «Поддержка»."""
    url = support_url(contact)
    return markup([btn(BTN_WRITE_SUPPORT, url=url, style=PRIMARY)] if url else [], back())


def docs_menu(offer_url: str | None, privacy_url: str | None) -> InlineKeyboardMarkup:
    """Экран «Документы»: ссылки на заданные документы и «Назад»."""
    return markup(
        [btn(BTN_OFFER, url=offer_url)] if offer_url else [],
        [btn(BTN_PRIVACY, url=privacy_url)] if privacy_url else [],
        back(),
    )


def bonus_menu(channel_url: str) -> InlineKeyboardMarkup:
    """Экран бонуса: открыть канал, проверить подписку, назад."""
    return markup(
        [btn(BTN_OPEN_CHANNEL, url=channel_url)],
        [btn(BTN_CHECK_SUB, cb=CB_BONUS_CHECK, style=PRIMARY)],
        back(),
    )


def bonus_done_menu() -> InlineKeyboardMarkup:
    """После выдачи бонуса: ключ и назад."""
    return markup([btn(BTN_KEY, cb=CB_KEY, style=PRIMARY)], back())
