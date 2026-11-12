"""Хендлеры бота: единое меню-карточка с баннером и навигацией внутри одного сообщения.

Все разделы показываются в том же сообщении: нажатие на inline-кнопку приходит как callback,
и бот правит сообщение через `edit_media` (баннер + подпись + клавиатура) вместо отправки
нового. Новое сообщение уходит только в ответ на команды (/start, /menu, /key, /help) и если
старое сообщение править нельзя. Логика экранов вынесена в функции `show_*`: их вызывают и
команды, и callback-хендлеры.
"""

import logging
from collections.abc import Awaitable, Callable

from aiogram import Bot, F, Router
from aiogram.enums import ChatMemberStatus
from aiogram.exceptions import TelegramAPIError, TelegramBadRequest
from aiogram.filters import Command, CommandStart
from aiogram.types import (
    CallbackQuery,
    InlineKeyboardMarkup,
    LinkPreviewOptions,
    Message,
    ReplyKeyboardRemove,
    User,
)

from tg_bot.backend.client import BackendClient
from tg_bot.backend.exceptions import (
    BackendError,
    ChannelBonusAlreadyGranted,
    SubscriptionNotFound,
    TrialAlreadyUsed,
)
from tg_bot.backend.schemas import Subscription, TelegramUser
from tg_bot.banners import Banners
from tg_bot.callbacks import (
    CB_BONUS,
    CB_BONUS_CHECK,
    CB_CONNECT,
    CB_DEVICES,
    CB_DOCS,
    CB_DOWNLOAD,
    CB_HELP,
    CB_HOWTO,
    CB_HOWTO_PREFIX,
    CB_KEY,
    CB_LEGACY_BUY,
    CB_LEGACY_SUBSCRIPTION,
    CB_MENU,
    CB_MY_SUB,
    CB_PAY_FAILED_PREFIX,
    CB_PAY_METHOD_PREFIX,
    CB_PLAN_PREFIX,
    CB_PLANS,
    CB_REFRESH_SUB,
    CB_RESET,
    CB_RESET_YES,
    CB_SUPPORT,
    CB_TRIAL,
)
from tg_bot.config import settings
from tg_bot.keyboards import (
    back_menu,
    bonus_done_menu,
    bonus_menu,
    devices_menu,
    docs_menu,
    howto_menu,
    howto_platform_menu,
    key_menu,
    main_menu,
    no_subscription_menu,
    pay_menu,
    pay_method_menu,
    plans_button_menu,
    plans_menu,
    reset_confirm_menu,
    subscription_menu,
    support_menu,
    trial_menu,
)
from tg_bot.texts import (
    BONUS_ALREADY_TEXT,
    BONUS_UNAVAILABLE_TEXT,
    CAPTION_MAX_LEN,
    DOCS_TEXT,
    ERROR_TEXT,
    HOWTO_PLATFORMS,
    HOWTO_TEXT,
    LEGACY_REPLY_BUTTONS,
    NO_SUCH_PLAN_TEXT,
    PAYMENT_FAILED_TEXT,
    RESET_CONFIRM_TEXT,
    TOAST_BONUS_DONE,
    TOAST_BONUS_NOT_SUBSCRIBED,
    TOAST_DEVICES_RESET,
    TRIAL_USED_TEXT,
    bonus_done_text,
    bonus_text,
    devices_text,
    howto_platform_text,
    is_active,
    key_text,
    menu_text,
    method_text,
    no_subscription_text,
    pay_text,
    plans_soon_text,
    plans_text,
    start_text,
    stats_text,
    subscription_text,
    support_text,
    trial_text,
    warning_action,
)

router = Router()
logger = logging.getLogger(__name__)
banners = Banners()

# В сообщениях много ссылок (инструкция, ключ): предпросмотр только мешал бы.
NO_PREVIEW = LinkPreviewOptions(is_disabled=True)

Event = Message | CallbackQuery


async def render(event: Event, screen: str, text: str, markup: InlineKeyboardMarkup) -> bool:
    """Показывает экран с баннером: правит текущее сообщение (callback) или шлёт новое (команда).

    Telegram отвечает ошибкой «message is not modified», если подпись и клавиатура не
    отличаются от текущих: это не сбой, возвращается False. Если сообщение править нельзя
    (старое текстовое сообщение без медиа, удалено, слишком старое), экран уходит новым.

    Args:
        event: Сообщение (команда) или callback (нажатие кнопки).
        screen: Ключ экрана: по нему выбирается баннер (`tg_bot.banners.BANNER_OF`).
        text: Подпись экрана в HTML-разметке (до 1024 символов).
        markup: Клавиатура экрана.

    Returns:
        True, если экран показан или изменён; False, если он уже выглядел так же.
    """
    if len(text) > CAPTION_MAX_LEN:
        logger.warning("Caption for screen %s is too long: %s chars", screen, len(text))
    media = banners.media(screen, text)

    if isinstance(event, Message):
        await _send_new(event, screen, text, markup)
        return True

    try:
        if media is not None:
            sent = await event.message.edit_media(media=media, reply_markup=markup)
            banners.remember(screen, sent)
        else:
            await event.message.edit_text(
                text, reply_markup=markup, link_preview_options=NO_PREVIEW
            )
    except TelegramBadRequest as e:
        if "message is not modified" in str(e):
            return False
        logger.warning("edit failed (%s), sending a new message", e)
        await _send_new(event.message, screen, text, markup)

    return True


async def _send_new(message: Message, screen: str, text: str, markup: InlineKeyboardMarkup) -> None:
    """Шлёт экран новым сообщением: с баннером, если он есть, иначе текстом."""
    media = banners.media(screen, text)
    if media is not None:
        sent = await message.answer_photo(photo=media.media, caption=text, reply_markup=markup)
        banners.remember(screen, sent)
    else:
        await message.answer(text, reply_markup=markup, link_preview_options=NO_PREVIEW)


async def render_error(event: Event) -> None:
    """Показывает «Не получилось» с кнопкой возврата в меню."""
    await render(event, "error", ERROR_TEXT, back_menu())


async def load_user(backend: BackendClient, telegram_id: int, username: str | None) -> TelegramUser:
    """Находит или создаёт пользователя бэкенда и передаёт ему актуальный ник."""
    return await backend.register(telegram_id, username)


async def load_subscription(backend: BackendClient, telegram_id: int) -> Subscription | None:
    """Возвращает подписку или None, если её ещё нет."""
    try:
        return await backend.get_subscription(telegram_id)
    except SubscriptionNotFound:
        return None


def menu_primary(sub: Subscription | None, trial_available: bool) -> str:
    """Главная кнопка меню по состоянию подписки (см. `keyboards.main_menu`)."""
    if sub is not None:
        return "key" if is_active(sub) else "renew"
    return "trial" if trial_available else "plan"


async def show_menu(
    event: Event, backend: BackendClient, tg_user: User, greet_new: bool = False
) -> bool:
    """Главное меню: строка о подписке и навигационные кнопки.

    Args:
        greet_new: Новому пользователю без подписки показать стартовый экран (при /start).
    """
    try:
        user = await load_user(backend, tg_user.id, tg_user.username)
        sub = await load_subscription(backend, tg_user.id) if user.has_remnawave_account else None
    except BackendError as e:
        logger.warning("show_menu failed for %s: %r", tg_user.id, e)
        await render_error(event)
        return True

    if greet_new and user.trial_available and sub is None:
        text, screen = start_text(tg_user.full_name), "start"
    else:
        text, screen = menu_text(sub, user.trial_available), "menu"

    markup = main_menu(
        menu_primary(sub, user.trial_available),
        bonus_available=bool(settings.bonus_channel) and user.channel_bonus_available,
        docs_available=bool(settings.docs_offer_url or settings.docs_privacy_url),
    )
    return await render(event, screen, text, markup)


async def show_no_subscription(event: Event, backend: BackendClient, telegram_id: int) -> bool:
    """Экран «Подписки нет»: пробный период (если доступен) или тарифы."""
    try:
        user = await load_user(backend, telegram_id, event.from_user.username)
    except BackendError as e:
        logger.warning("show_no_subscription failed for %s: %r", telegram_id, e)
        await render_error(event)
        return True

    return await render(
        event,
        "nosub",
        no_subscription_text(user.trial_available),
        no_subscription_menu(user.trial_available),
    )


async def show_my_sub(event: Event, backend: BackendClient, telegram_id: int) -> bool:
    """Экран «Моя подписка»."""
    try:
        sub = await load_subscription(backend, telegram_id)
        if sub is None:
            return await show_no_subscription(event, backend, telegram_id)
    except BackendError as e:
        logger.warning("show_my_sub failed for %s: %r", telegram_id, e)
        await render_error(event)
        return True

    return await render(
        event,
        "subscription",
        subscription_text(telegram_id, sub),
        subscription_menu(warning_action(sub)),
    )


async def show_key(event: Event, backend: BackendClient, telegram_id: int) -> bool:
    """Экран «Мой ключ». Если подписки нет — экран с пробным периодом/тарифами."""
    try:
        sub = await load_subscription(backend, telegram_id)
        if sub is None:
            return await show_no_subscription(event, backend, telegram_id)
    except BackendError as e:
        logger.warning("show_key failed for %s: %r", telegram_id, e)
        await render_error(event)
        return True

    return await render(
        event, "key", key_text(sub), key_menu(sub.subscription_url, warning_action(sub))
    )


async def show_devices(event: Event, backend: BackendClient, telegram_id: int) -> bool:
    """Экран «Устройства»."""
    try:
        sub = await load_subscription(backend, telegram_id)
        if sub is None:
            return await show_no_subscription(event, backend, telegram_id)
    except BackendError as e:
        logger.warning("show_devices failed for %s: %r", telegram_id, e)
        await render_error(event)
        return True

    return await render(event, "devices", devices_text(sub), devices_menu())


async def show_plans(event: Event, backend: BackendClient, telegram_id: int) -> bool:
    """Экран «Тарифы»: кнопка на каждый тариф; при выключенной оплате — цены списком."""
    try:
        catalog = await backend.get_plans(telegram_id)
    except BackendError as e:
        logger.warning("get_plans failed for %s: %r", telegram_id, e)
        await render_error(event)
        return True

    if not catalog.payments_enabled:
        text = plans_soon_text(catalog.plans, settings.docs_offer_url)
        return await render(event, "plans", text, back_menu())

    return await render(
        event, "plans", plans_text(settings.docs_offer_url), plans_menu(catalog.plans)
    )


async def show_howto(event: Event) -> bool:
    """Экран «Как подключить»: выбор платформы."""
    return await render(event, "howto", HOWTO_TEXT, howto_menu())


async def show_support(event: Event, telegram_id: int) -> bool:
    """Экран «Поддержка»."""
    return await render(
        event,
        "support",
        support_text(settings.support_contact, telegram_id),
        support_menu(settings.support_contact),
    )


async def remove_reply_keyboard(message: Message) -> None:
    """Убирает прежнее нижнее меню, которое осталось в чате у старых пользователей.

    ReplyKeyboardRemove можно передать только вместе с сообщением, поэтому бот шлёт
    служебное сообщение и сразу его удаляет.
    """
    try:
        service_message = await message.answer("⌛", reply_markup=ReplyKeyboardRemove())
        await service_message.delete()
    except TelegramBadRequest as e:
        logger.warning("remove_reply_keyboard failed: %s", e)


# ── Команды ──


@router.message(CommandStart())
async def cmd_start(message: Message, backend: BackendClient) -> None:
    """Команда /start: снимает старую reply-клавиатуру и показывает меню (новому — старт)."""
    await remove_reply_keyboard(message)
    await show_menu(message, backend, message.from_user, greet_new=True)


@router.message(Command("menu"))
async def cmd_menu(message: Message, backend: BackendClient) -> None:
    """Команда /menu: главное меню."""
    await show_menu(message, backend, message.from_user)


@router.message(Command("key"))
async def cmd_key(message: Message, backend: BackendClient) -> None:
    """Команда /key: экран «Мой ключ»."""
    await show_key(message, backend, message.from_user.id)


@router.message(Command("help"))
async def cmd_help(message: Message) -> None:
    """Команда /help: экран «Как подключить»."""
    await show_howto(message)


@router.message(Command("stats"))
async def cmd_stats(message: Message, backend: BackendClient) -> None:
    """Команда /stats (только для ADMIN_IDS): счётчики пользователей и бонусов."""
    if message.from_user.id not in settings.admin_id_set:
        return
    try:
        stats = await backend.stats()
    except BackendError as e:
        logger.warning("stats failed: %r", e)
        await message.answer(ERROR_TEXT)
        return
    await message.answer(stats_text(stats))


@router.message(F.text.in_(LEGACY_REPLY_BUTTONS))
async def on_legacy_reply_button(message: Message, backend: BackendClient) -> None:
    """Нажатие на кнопку прежнего нижнего меню: убираем клавиатуру и открываем новое меню."""
    await remove_reply_keyboard(message)
    await show_menu(message, backend, message.from_user)


# ── Навигация ──


async def answer_after(callback: CallbackQuery, action: Callable[[], Awaitable[bool]]) -> None:
    """Выполняет показ экрана и всегда отвечает на callback (иначе у кнопки крутятся часики)."""
    try:
        await action()
    finally:
        await callback.answer()


@router.callback_query(F.data == CB_MENU)
async def on_menu(callback: CallbackQuery, backend: BackendClient) -> None:
    """Кнопка «Назад» / «Меню»: главное меню."""
    await answer_after(callback, lambda: show_menu(callback, backend, callback.from_user))


@router.callback_query(F.data.in_({CB_CONNECT, CB_KEY}))
async def on_key(callback: CallbackQuery, backend: BackendClient) -> None:
    """Кнопка «Мой ключ» (и «Подключиться» из прежних сообщений)."""
    await answer_after(callback, lambda: show_key(callback, backend, callback.from_user.id))


@router.callback_query(F.data.in_({CB_MY_SUB, CB_REFRESH_SUB, CB_LEGACY_SUBSCRIPTION}))
async def on_my_sub(callback: CallbackQuery, backend: BackendClient) -> None:
    """Кнопка «Подписка» (и «Обновить» / «Моя подписка» из прежних сообщений)."""
    await answer_after(callback, lambda: show_my_sub(callback, backend, callback.from_user.id))


@router.callback_query(F.data.in_({CB_PLANS, CB_LEGACY_BUY}))
async def on_plans(callback: CallbackQuery, backend: BackendClient) -> None:
    """Кнопки «Тарифы» и «Продлить» (и «Купить» из прежних сообщений)."""
    await answer_after(callback, lambda: show_plans(callback, backend, callback.from_user.id))


@router.callback_query(F.data.in_({CB_HOWTO, CB_HELP, CB_DOWNLOAD}))
async def on_howto(callback: CallbackQuery) -> None:
    """Кнопка «Как подключить» (и «Помощь» / «Скачать Happ» из прежних сообщений)."""
    await answer_after(callback, lambda: show_howto(callback))


@router.callback_query(F.data.startswith(CB_HOWTO_PREFIX))
async def on_howto_platform(callback: CallbackQuery) -> None:
    """Инструкция для выбранной платформы."""
    platform = callback.data.removeprefix(CB_HOWTO_PREFIX)
    if platform not in HOWTO_PLATFORMS:
        await answer_after(callback, lambda: show_howto(callback))
        return
    await answer_after(
        callback,
        lambda: render(
            callback, "howto", howto_platform_text(platform), howto_platform_menu(platform)
        ),
    )


@router.callback_query(F.data == CB_SUPPORT)
async def on_support(callback: CallbackQuery) -> None:
    """Кнопка «Поддержка»."""
    await answer_after(callback, lambda: show_support(callback, callback.from_user.id))


@router.callback_query(F.data == CB_DOCS)
async def on_docs(callback: CallbackQuery) -> None:
    """Кнопка «Документы»."""
    markup = docs_menu(settings.docs_offer_url, settings.docs_privacy_url)
    await answer_after(callback, lambda: render(callback, "docs", DOCS_TEXT, markup))


@router.callback_query(F.data == CB_DEVICES)
async def on_devices(callback: CallbackQuery, backend: BackendClient) -> None:
    """Кнопки «Устройства» и «Освободить место»."""
    await answer_after(callback, lambda: show_devices(callback, backend, callback.from_user.id))


# ── Пробный период и бонус ──


@router.callback_query(F.data == CB_TRIAL)
async def on_trial(callback: CallbackQuery, backend: BackendClient) -> None:
    """Кнопка «Попробовать бесплатно»: выдаёт пробный период."""
    try:
        sub = await backend.start_trial(callback.from_user.id)
    except TrialAlreadyUsed:
        await render(callback, "trial", TRIAL_USED_TEXT, plans_button_menu())
    except BackendError as e:
        logger.warning("start_trial failed for %s: %r", callback.from_user.id, e)
        await render_error(callback)
    else:
        await render(callback, "trial", trial_text(sub), trial_menu())
    finally:
        await callback.answer()


@router.callback_query(F.data == CB_BONUS)
async def on_bonus(callback: CallbackQuery) -> None:
    """Кнопка «+N дней за подписку»: экран с каналом и проверкой."""
    if not settings.bonus_channel:
        await answer_after(
            callback, lambda: render(callback, "bonus", BONUS_UNAVAILABLE_TEXT, back_menu())
        )
        return
    await answer_after(
        callback,
        lambda: render(
            callback,
            "bonus",
            bonus_text(settings.bonus_channel),
            bonus_menu(settings.bonus_channel_url),
        ),
    )


async def is_channel_member(bot: Bot, channel: str, user_id: int) -> bool:
    """Подписан ли пользователь на канал (бот должен быть администратором канала).

    Raises:
        TelegramAPIError: Канал не найден, бот не администратор или Telegram недоступен.
    """
    member = await bot.get_chat_member(chat_id=channel, user_id=user_id)
    if member.status in (
        ChatMemberStatus.CREATOR,
        ChatMemberStatus.ADMINISTRATOR,
        ChatMemberStatus.MEMBER,
    ):
        return True
    if member.status == ChatMemberStatus.RESTRICTED:
        return bool(getattr(member, "is_member", False))
    return False


@router.callback_query(F.data == CB_BONUS_CHECK)
async def on_bonus_check(callback: CallbackQuery, backend: BackendClient, bot: Bot) -> None:
    """Кнопка «Проверить подписку»: подписан → бонус через бэкенд, иначе подсказка."""
    telegram_id = callback.from_user.id
    toast = ""
    try:
        if not settings.bonus_channel:
            await render(callback, "bonus", BONUS_UNAVAILABLE_TEXT, back_menu())
            return
        try:
            subscribed = await is_channel_member(bot, settings.bonus_channel, telegram_id)
        except TelegramAPIError as e:
            logger.warning("get_chat_member failed for %s: %s", telegram_id, e)
            await render_error(callback)
            return
        if not subscribed:
            toast = TOAST_BONUS_NOT_SUBSCRIBED
            await render(
                callback,
                "bonus",
                bonus_text(settings.bonus_channel, not_subscribed=True),
                bonus_menu(settings.bonus_channel_url),
            )
            return
        try:
            sub = await backend.channel_bonus(telegram_id)
        except ChannelBonusAlreadyGranted:
            await render(callback, "bonus", BONUS_ALREADY_TEXT, back_menu())
            return
        except BackendError as e:
            logger.warning("channel_bonus failed for %s: %r", telegram_id, e)
            await render_error(callback)
            return
        logger.info("channel bonus granted to %s", telegram_id)
        toast = TOAST_BONUS_DONE
        await render(callback, "bonus", bonus_done_text(sub), bonus_done_menu())
    finally:
        await callback.answer(toast)


# ── Устройства ──


@router.callback_query(F.data == CB_RESET)
async def on_reset(callback: CallbackQuery) -> None:
    """Кнопка «Отключить все»: подтверждение."""
    await answer_after(
        callback, lambda: render(callback, "devices", RESET_CONFIRM_TEXT, reset_confirm_menu())
    )


@router.callback_query(F.data == CB_RESET_YES)
async def on_reset_confirmed(callback: CallbackQuery, backend: BackendClient) -> None:
    """Кнопка «Отключить»: отключает все устройства и возвращает на экран устройств."""
    telegram_id = callback.from_user.id
    toast = ""
    try:
        await backend.reset_devices(telegram_id)
        toast = TOAST_DEVICES_RESET
    except SubscriptionNotFound:
        await show_no_subscription(callback, backend, telegram_id)
    except BackendError as e:
        logger.warning("reset_devices failed for %s: %r", telegram_id, e)
        await render_error(callback)
    else:
        await show_devices(callback, backend, telegram_id)
    finally:
        await callback.answer(toast)


# ── Оплата ──


@router.callback_query(F.data.startswith(CB_PLAN_PREFIX))
async def on_plan(callback: CallbackQuery, backend: BackendClient) -> None:
    """Выбор тарифа: выбор способа оплаты (если есть) или сразу ссылка на оплату."""
    code = callback.data.removeprefix(CB_PLAN_PREFIX)
    await start_payment(callback, backend, code, method=None)


@router.callback_query(F.data.startswith(CB_PAY_METHOD_PREFIX))
async def on_pay_method(callback: CallbackQuery, backend: BackendClient) -> None:
    """Выбран способ оплаты («paym:<способ>:<код тарифа>»): создаёт платёж этим способом."""
    method, _, code = callback.data.removeprefix(CB_PAY_METHOD_PREFIX).partition(":")
    await start_payment(callback, backend, code, method=method)


@router.callback_query(F.data.startswith(CB_PAY_FAILED_PREFIX))
async def on_pay_failed(callback: CallbackQuery, backend: BackendClient) -> None:
    """«Не получилось оплатить?»: назад к выбору способа оплаты для того же тарифа."""
    code = callback.data.removeprefix(CB_PAY_FAILED_PREFIX)
    await start_payment(callback, backend, code, method=None)


async def start_payment(
    callback: CallbackQuery, backend: BackendClient, code: str, method: str | None
) -> None:
    """Общий шаг оплаты для выбора тарифа и выбора способа.

    Название и цену берём из свежего каталога бэкенда, а не из callback_data. Способ из
    кнопки сверяется с каталогом: кнопка из старого сообщения не должна создать платёж
    способом, которого уже нет.
    """
    try:
        catalog = await backend.get_plans(callback.from_user.id)
        if not catalog.payments_enabled:
            text = plans_soon_text(catalog.plans, settings.docs_offer_url)
            await render(callback, "plans", text, back_menu())
            return

        plan = next((p for p in catalog.plans if p.code == code), None)
        if plan is None:
            await render(callback, "plans", NO_SUCH_PLAN_TEXT, plans_button_menu())
            return

        if catalog.payment_methods and method not in catalog.payment_methods:
            await render(
                callback,
                "method",
                method_text(plan.title, plan.price_rub),
                pay_method_menu(plan.code, catalog.payment_methods),
            )
            return
        if not catalog.payment_methods:
            method = None

        payment = await backend.create_payment(callback.from_user.id, plan.code, method)
    except BackendError as e:
        logger.warning("start_payment failed for %s (plan %s): %r", callback.from_user.id, code, e)
        await render(callback, "pay", PAYMENT_FAILED_TEXT, plans_button_menu())
    else:
        await render(
            callback,
            "pay",
            pay_text(plan.title, plan.price_rub),
            pay_menu(payment.confirmation_url, plan.code),
        )
    finally:
        await callback.answer()
