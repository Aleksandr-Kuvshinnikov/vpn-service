"""Хендлеры бота: единое меню-карточка с навигацией внутри одного сообщения.

Все разделы («Моя подписка», «Мой ключ», «Тарифы», «Помощь» и т. д.) показываются в том же
сообщении: нажатие на inline-кнопку приходит как callback, а бот правит сообщение через
`edit_text` вместо отправки нового. Новое сообщение отправляется только в ответ на текстовые
команды (/start, /menu). Логика экранов вынесена в функции `show_*`: их вызывают и команды,
и callback-хендлеры, поэтому копипасты нет.
"""

import logging
from collections.abc import Awaitable, Callable

from aiogram import F, Router
from aiogram.exceptions import TelegramBadRequest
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
    SubscriptionNotFound,
    TrialAlreadyUsed,
)
from tg_bot.backend.schemas import Subscription, TelegramUser
from tg_bot.callbacks import (
    CB_CONNECT,
    CB_DOCS,
    CB_DOWNLOAD,
    CB_HELP,
    CB_KEY,
    CB_LEGACY_BUY,
    CB_LEGACY_SUBSCRIPTION,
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
from tg_bot.config import settings
from tg_bot.keyboards import (
    back_menu,
    docs_menu,
    download_menu,
    key_menu,
    main_menu,
    no_subscription_menu,
    pay_menu,
    pay_method_menu,
    plans_menu,
    reset_confirm_menu,
    subscription_menu,
)
from tg_bot.texts import (
    DOCS_TEXT,
    DOWNLOAD_TEXT,
    LEGACY_REPLY_BUTTONS,
    NO_SUCH_PLAN,
    TOAST_DEVICES_RESET,
    TOAST_REFRESHED,
    TOAST_UP_TO_DATE,
    TRIAL_ACTIVATED,
    TRIAL_ALREADY_USED,
    UNAVAILABLE,
    choose_method_text,
    choose_plan_text,
    help_text,
    key_text,
    menu_text,
    no_subscription_text,
    plan_summary,
    plans_soon_text,
    reset_confirm_text,
    subscription_text,
    welcome_new,
)

router = Router()
logger = logging.getLogger(__name__)

# В сообщениях много ссылок (инструкция, ключ): предпросмотр только мешал бы.
NO_PREVIEW = LinkPreviewOptions(is_disabled=True)

Event = Message | CallbackQuery


async def render(event: Event, text: str, markup: InlineKeyboardMarkup) -> bool:
    """Показывает экран: правит текущее сообщение (callback) или шлёт новое (команда).

    Telegram отвечает ошибкой «message is not modified», если новый текст и клавиатура
    не отличаются от текущих (например, «Обновить» при тех же данных). Это не сбой, а
    повод сказать «данные актуальны», поэтому она гасится и возвращается False.
    Если сообщение править нельзя (слишком старое, удалено), экран уходит новым сообщением.

    Args:
        event: Сообщение (команда) или callback (нажатие кнопки).
        text: Текст экрана в HTML-разметке.
        markup: Клавиатура экрана.

    Returns:
        True, если экран показан или изменён; False, если он уже выглядел так же.
    """
    if isinstance(event, Message):
        await event.answer(text, reply_markup=markup, link_preview_options=NO_PREVIEW)
        return True

    try:
        await event.message.edit_text(
            text, reply_markup=markup, link_preview_options=NO_PREVIEW
        )
    except TelegramBadRequest as e:
        if "message is not modified" in str(e):
            return False
        logger.warning("edit_text failed (%s), sending a new message", e)
        await event.message.answer(
            text, reply_markup=markup, link_preview_options=NO_PREVIEW
        )

    return True


async def render_error(event: Event) -> None:
    """Показывает «Сервис временно недоступен» с кнопкой возврата в меню."""
    await render(event, UNAVAILABLE, back_menu())


async def load_user(
    backend: BackendClient, telegram_id: int, username: str | None
) -> TelegramUser:
    """Находит или создаёт пользователя бэкенда (флаги trial_available и т. п.).

    Заодно передаёт бэкенду актуальный ник (`event.from_user.username`), чтобы тот
    держал его в базе и в описании пользователя в панели.
    """
    return await backend.register(telegram_id, username)


async def load_subscription(
    backend: BackendClient, telegram_id: int
) -> Subscription | None:
    """Возвращает подписку или None, если её ещё нет."""
    try:
        return await backend.get_subscription(telegram_id)
    except SubscriptionNotFound:
        return None


async def show_menu(
    event: Event, backend: BackendClient, tg_user: User, greet_new: bool = False
) -> bool:
    """Главное меню: приветствие, строка о подписке и навигационные кнопки.

    Args:
        event: Сообщение (команда) или callback (нажатие «Назад»).
        backend: Клиент бэкенда.
        tg_user: Пользователь Telegram (имя для приветствия).
        greet_new: Для нового пользователя без подписки показать развёрнутое
            приветствие «Что ты получишь» вместо короткой строки (при первом /start).

    Returns:
        True, если экран показан или изменён.
    """
    try:
        user = await load_user(backend, tg_user.id, tg_user.username)
        sub = (
            await load_subscription(backend, tg_user.id)
            if user.has_remnawave_account
            else None
        )
    except BackendError as e:
        logger.warning("show_menu failed for %s: %r", tg_user.id, e)
        await render_error(event)
        return True

    if greet_new and user.trial_available and sub is None:
        text = welcome_new(tg_user.full_name)
    else:
        text = menu_text(tg_user.full_name, sub, user.trial_available)

    docs_available = bool(settings.docs_offer_url or settings.docs_privacy_url)
    return await render(event, text, main_menu(user.trial_available, docs_available))


async def show_no_subscription(
    event: Event, backend: BackendClient, telegram_id: int
) -> bool:
    """Экран «Подписки нет»: предлагает триал (если доступен) или тарифы."""
    try:
        user = await load_user(backend, telegram_id, event.from_user.username)
    except BackendError as e:
        logger.warning("show_no_subscription failed for %s: %r", telegram_id, e)
        await render_error(event)
        return True

    return await render(
        event,
        no_subscription_text(user.trial_available),
        no_subscription_menu(user.trial_available),
    )


async def show_my_sub(event: Event, backend: BackendClient, telegram_id: int) -> bool:
    """Экран «Моя подписка»: ID, тариф, срок, остаток дней и устройства."""
    try:
        sub = await load_subscription(backend, telegram_id)
        if sub is None:
            return await show_no_subscription(event, backend, telegram_id)
    except BackendError as e:
        logger.warning("show_my_sub failed for %s: %r", telegram_id, e)
        await render_error(event)
        return True

    return await render(event, subscription_text(telegram_id, sub), subscription_menu())


async def show_key(event: Event, backend: BackendClient, telegram_id: int) -> bool:
    """Экран «Мой ключ» (он же «Подключиться»): ссылка подписки и короткая инструкция.

    Если подписки нет, вместо ключа показывается экран с триалом/тарифами.
    """
    try:
        sub = await load_subscription(backend, telegram_id)
        if sub is None:
            return await show_no_subscription(event, backend, telegram_id)
    except BackendError as e:
        logger.warning("show_key failed for %s: %r", telegram_id, e)
        await render_error(event)
        return True

    return await render(event, key_text(sub), key_menu(sub.subscription_url))


async def show_plans(event: Event, backend: BackendClient, telegram_id: int) -> bool:
    """Экран «Тарифы»: кнопка на каждый тариф с ценой, цены берутся у бэкенда."""
    try:
        catalog = await backend.get_plans(telegram_id)
    except BackendError as e:
        logger.warning("get_plans failed for %s: %r", telegram_id, e)
        await render_error(event)
        return True

    if not catalog.payments_enabled:
        text = plans_soon_text(catalog.plans, settings.docs_offer_url)
        return await render(event, text, back_menu())

    text = choose_plan_text(settings.docs_offer_url)
    return await render(event, text, plans_menu(catalog.plans))


async def remove_reply_keyboard(message: Message) -> None:
    """Убирает прежнее нижнее меню, которое осталось в чате у старых пользователей.

    ReplyKeyboardRemove можно передать только вместе с сообщением, поэтому бот шлёт
    служебное сообщение и сразу его удаляет: пользователь его почти не замечает.
    """
    try:
        service_message = await message.answer("⌛", reply_markup=ReplyKeyboardRemove())
        await service_message.delete()
    except TelegramBadRequest as e:
        logger.warning("remove_reply_keyboard failed: %s", e)


@router.message(CommandStart())
async def cmd_start(message: Message, backend: BackendClient) -> None:
    """Команда /start: снимает старую reply-клавиатуру и показывает меню.

    Новому пользователю без подписки показывается развёрнутое приветствие
    («Что ты получишь»), остальным — короткая карточка меню.
    """
    await remove_reply_keyboard(message)
    await show_menu(message, backend, message.from_user, greet_new=True)


@router.message(Command("menu"))
async def cmd_menu(message: Message, backend: BackendClient) -> None:
    """Команда /menu: главное меню."""
    await show_menu(message, backend, message.from_user)


@router.message(F.text.in_(LEGACY_REPLY_BUTTONS))
async def on_legacy_reply_button(message: Message, backend: BackendClient) -> None:
    """Нажатие на кнопку прежнего нижнего меню: убираем клавиатуру и открываем новое меню."""
    await remove_reply_keyboard(message)
    await show_menu(message, backend, message.from_user)


async def answer_after(
    callback: CallbackQuery, action: Callable[[], Awaitable[bool]]
) -> None:
    """Выполняет показ экрана и всегда отвечает на callback (иначе у кнопки крутится часики).

    Args:
        callback: Нажатие кнопки.
        action: Функция, показывающая экран; возвращает False, если экран не изменился.
    """
    try:
        await action()
    finally:
        await callback.answer()


@router.callback_query(F.data == CB_MENU)
async def on_menu(callback: CallbackQuery, backend: BackendClient) -> None:
    """Кнопка «Назад»: возврат в главное меню."""
    await answer_after(
        callback, lambda: show_menu(callback, backend, callback.from_user)
    )


@router.callback_query(F.data.in_({CB_CONNECT, CB_KEY}))
async def on_key(callback: CallbackQuery, backend: BackendClient) -> None:
    """Кнопки «Подключиться» и «Мой ключ»: экран с ключом (или предложение триала/тарифа)."""
    await answer_after(
        callback, lambda: show_key(callback, backend, callback.from_user.id)
    )


@router.callback_query(F.data.in_({CB_MY_SUB, CB_LEGACY_SUBSCRIPTION}))
async def on_my_sub(callback: CallbackQuery, backend: BackendClient) -> None:
    """Кнопка «Моя подписка» (и такая же кнопка из прежних сообщений)."""
    await answer_after(
        callback, lambda: show_my_sub(callback, backend, callback.from_user.id)
    )


@router.callback_query(F.data == CB_REFRESH_SUB)
async def on_refresh_sub(callback: CallbackQuery, backend: BackendClient) -> None:
    """Кнопка «Обновить»: перезапрашивает данные подписки.

    Если ничего не изменилось, Telegram откажется менять сообщение — тогда
    пользователь увидит подсказку «Данные актуальны», а не ошибку. При сбое бэкенда
    показывается экран ошибки без подсказки: «Обновлено» было бы неправдой.
    """
    telegram_id = callback.from_user.id
    toast = ""
    try:
        sub = await load_subscription(backend, telegram_id)
        if sub is None:
            changed = await show_no_subscription(callback, backend, telegram_id)
        else:
            changed = await render(
                callback, subscription_text(telegram_id, sub), subscription_menu()
            )
        toast = TOAST_REFRESHED if changed else TOAST_UP_TO_DATE
    except BackendError as e:
        logger.warning("refresh_sub failed for %s: %r", telegram_id, e)
        await render_error(callback)
    finally:
        await callback.answer(toast)


@router.callback_query(F.data.in_({CB_PLANS, CB_LEGACY_BUY}))
async def on_plans(callback: CallbackQuery, backend: BackendClient) -> None:
    """Кнопки «Тарифы» и «Продлить» (и «Купить» из прежних сообщений)."""
    await answer_after(
        callback, lambda: show_plans(callback, backend, callback.from_user.id)
    )


@router.callback_query(F.data == CB_HELP)
async def on_help(callback: CallbackQuery) -> None:
    """Кнопка «Помощь»: инструкция по подключению и контакт поддержки."""
    await answer_after(
        callback,
        lambda: render(callback, help_text(settings.support_contact), back_menu()),
    )


@router.callback_query(F.data == CB_DOCS)
async def on_docs(callback: CallbackQuery) -> None:
    """Кнопка «Документы»: ссылки на оферту и политику конфиденциальности."""
    markup = docs_menu(settings.docs_offer_url, settings.docs_privacy_url)
    await answer_after(callback, lambda: render(callback, DOCS_TEXT, markup))


@router.callback_query(F.data == CB_DOWNLOAD)
async def on_download(callback: CallbackQuery) -> None:
    """Кнопка «Скачать Happ»: ссылки на приложение по платформам."""
    await answer_after(
        callback, lambda: render(callback, DOWNLOAD_TEXT, download_menu())
    )


@router.callback_query(F.data == CB_TRIAL)
async def on_trial(callback: CallbackQuery, backend: BackendClient) -> None:
    """Кнопка «Попробовать бесплатно»: выдаёт пробный период и показывает ключ."""
    try:
        sub = await backend.start_trial(callback.from_user.id)
    except TrialAlreadyUsed:
        await render(callback, TRIAL_ALREADY_USED, back_menu())
    except BackendError as e:
        logger.warning("start_trial failed for %s: %r", callback.from_user.id, e)
        await render_error(callback)
    else:
        text = f"{TRIAL_ACTIVATED}\n\n{key_text(sub)}"
        await render(callback, text, key_menu(sub.subscription_url))
    finally:
        await callback.answer()


@router.callback_query(F.data == CB_RESET)
async def on_reset(callback: CallbackQuery, backend: BackendClient) -> None:
    """Кнопка «Отключить все устройства»: просит подтверждение (Да/Нет)."""
    telegram_id = callback.from_user.id
    try:
        sub = await load_subscription(backend, telegram_id)
        if sub is None:
            await show_no_subscription(callback, backend, telegram_id)
        else:
            await render(
                callback, reset_confirm_text(sub.device_limit), reset_confirm_menu()
            )
    except BackendError as e:
        logger.warning("on_reset failed for %s: %r", telegram_id, e)
        await render_error(callback)
    finally:
        await callback.answer()


@router.callback_query(F.data == CB_RESET_YES)
async def on_reset_confirmed(callback: CallbackQuery, backend: BackendClient) -> None:
    """Кнопка «Да»: отключает все устройства и возвращает на экран подписки."""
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
        await show_my_sub(callback, backend, telegram_id)
    finally:
        await callback.answer(toast)


@router.callback_query(F.data.startswith(CB_PLAN_PREFIX))
async def on_plan(callback: CallbackQuery, backend: BackendClient) -> None:
    """Выбор тарифа: если платёжка даёт выбор способа оплаты, показывает «СБП» / «Картой»,
    иначе сразу создаёт платёж и показывает кнопку «Оплатить».

    Название и цену берём из свежего списка тарифов бэкенда, а не из callback_data:
    в нём только код тарифа, а цену нельзя доверять данным из кнопки.
    """
    code = callback.data.removeprefix(CB_PLAN_PREFIX)
    await start_payment(callback, backend, code, method=None)


@router.callback_query(F.data.startswith(CB_PAY_METHOD_PREFIX))
async def on_pay_method(callback: CallbackQuery, backend: BackendClient) -> None:
    """Выбран способ оплаты («paym:<способ>:<код тарифа>»): создаёт платёж этим способом."""
    method, _, code = callback.data.removeprefix(CB_PAY_METHOD_PREFIX).partition(":")
    await start_payment(callback, backend, code, method=method)


async def start_payment(
    callback: CallbackQuery, backend: BackendClient, code: str, method: str | None
) -> None:
    """Общий шаг оплаты для выбора тарифа и выбора способа.

    Способ из кнопки сверяется со свежим каталогом бэкенда: кнопка из старого сообщения не
    должна создать платёж способом, которого уже нет. Если способы есть, а выбран ещё не был,
    показывается их список.
    """
    try:
        catalog = await backend.get_plans(callback.from_user.id)
        if not catalog.payments_enabled:
            # Кнопка из старого сообщения, пока оплата была включена.
            text = plans_soon_text(catalog.plans, settings.docs_offer_url)
            await render(callback, text, back_menu())
            return

        plan = next((p for p in catalog.plans if p.code == code), None)
        if plan is None:
            await render(callback, NO_SUCH_PLAN, back_menu())
            return

        if catalog.payment_methods and method not in catalog.payment_methods:
            # Способ не выбран или кнопка устарела: показываем актуальный список.
            await render(
                callback,
                choose_method_text(plan.title, plan.price_rub),
                pay_method_menu(plan.code, catalog.payment_methods),
            )
            return
        if not catalog.payment_methods:
            method = None

        payment = await backend.create_payment(callback.from_user.id, plan.code, method)
    except BackendError as e:
        logger.warning(
            "start_payment failed for %s (plan %s): %r", callback.from_user.id, code, e
        )
        await render_error(callback)
    else:
        await render(
            callback,
            plan_summary(plan.title, plan.price_rub),
            pay_menu(payment.confirmation_url),
        )
    finally:
        await callback.answer()
