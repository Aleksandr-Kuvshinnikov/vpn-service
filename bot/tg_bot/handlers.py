"""Хендлеры бота: команда /start, кнопки нижнего меню и inline-кнопки.

Логика «показать подписку» и «показать тарифы» вынесена в общие функции
`show_subscription` и `show_plans`: их вызывают и хендлеры кнопок нижнего меню, и
callback-хендлеры (кнопки в старых сообщениях), так что копипасты нет.
"""

import logging

from aiogram import F, Router
from aiogram.filters import CommandStart
from aiogram.types import CallbackQuery, LinkPreviewOptions, Message

from tg_bot.backend.client import BackendClient
from tg_bot.backend.exceptions import (
    BackendError,
    SubscriptionNotFound,
    TrialAlreadyUsed,
)
from tg_bot.config import settings
from tg_bot.keyboards import pay_button, plans_menu, reply_menu, welcome_menu
from tg_bot.texts import (
    BTN_HOWTO,
    BTN_PLANS,
    BTN_SUBSCRIPTION,
    BTN_SUPPORT,
    CHOOSE_PLAN,
    HOWTO,
    MENU_HINT,
    NO_SUBSCRIPTION,
    NO_SUCH_PLAN,
    TRIAL_ACTIVATED,
    TRIAL_ALREADY_USED,
    UNAVAILABLE,
    format_subscription,
    plan_summary,
    support_text,
    welcome_back,
    welcome_new,
)

router = Router()
logger = logging.getLogger(__name__)


async def show_subscription(message: Message, backend: BackendClient, telegram_id: int) -> None:
    """Показывает текущую подписку пользователя или объясняет, что её ещё нет.

    Общая для кнопки нижнего меню «Моя подписка» и inline-кнопки в старых сообщениях.

    Args:
        message: Сообщение, в чат которого отвечаем.
        backend: Клиент бэкенда.
        telegram_id: Telegram ID пользователя (у callback он в `callback.from_user`,
            а не в `callback.message`, поэтому передаётся явно).
    """
    try:
        sub = await backend.get_subscription(telegram_id)
    except SubscriptionNotFound:
        await message.answer(NO_SUBSCRIPTION)
    except BackendError as e:
        logger.warning("get_subscription failed for %s: %r", telegram_id, e)
        await message.answer(UNAVAILABLE)
    else:
        await message.answer(format_subscription(sub))


async def show_plans(message: Message, backend: BackendClient, telegram_id: int) -> None:
    """Показывает список тарифов с ценами кнопками.

    Общая для кнопки нижнего меню «Тарифы» и inline-кнопки «Купить» в старых сообщениях.

    Args:
        message: Сообщение, в чат которого отвечаем.
        backend: Клиент бэкенда.
        telegram_id: Telegram ID пользователя (для лога).
    """
    try:
        plans = await backend.get_plans()
    except BackendError as e:
        logger.warning("get_plans failed for %s: %r", telegram_id, e)
        await message.answer(UNAVAILABLE)
    else:
        await message.answer(CHOOSE_PLAN, reply_markup=plans_menu(plans))


@router.message(CommandStart())
async def cmd_start(message: Message, backend: BackendClient) -> None:
    """Регистрирует пользователя и показывает приветствие с нижним меню.

    У одного сообщения в Telegram может быть только одна клавиатура: либо inline
    (кнопки под сообщением), либо reply (постоянное нижнее меню). Поэтому:
    - новому пользователю — два сообщения: приветствие с inline-кнопкой «Попробовать
      бесплатно», затем короткая подсказка, к которой прикреплено нижнее меню;
    - вернувшемуся — одно сообщение «С возвращением…» сразу с нижним меню.
    Нижнее меню остаётся на экране после отправки, поэтому порядок сообщений
    на него не влияет.
    """
    telegram_id = message.from_user.id
    try:
        user = await backend.register(telegram_id)
    except BackendError as e:
        logger.warning("register failed for %s: %r", telegram_id, e)
        await message.answer(UNAVAILABLE)
        return

    name = message.from_user.full_name

    if user.trial_available:
        await message.answer(welcome_new(name), reply_markup=welcome_menu(user))
        await message.answer(MENU_HINT, reply_markup=reply_menu())
    else:
        await message.answer(welcome_back(name), reply_markup=reply_menu())


@router.message(F.text == BTN_SUBSCRIPTION)
async def on_subscription_button(message: Message, backend: BackendClient) -> None:
    """Кнопка нижнего меню «Моя подписка»."""
    await show_subscription(message, backend, message.from_user.id)


@router.message(F.text == BTN_PLANS)
async def on_plans_button(message: Message, backend: BackendClient) -> None:
    """Кнопка нижнего меню «Тарифы»."""
    await show_plans(message, backend, message.from_user.id)


@router.message(F.text == BTN_HOWTO)
async def on_howto_button(message: Message) -> None:
    """Кнопка нижнего меню «Как подключить»: инструкция без предпросмотра ссылок."""
    await message.answer(HOWTO, link_preview_options=LinkPreviewOptions(is_disabled=True))


@router.message(F.text == BTN_SUPPORT)
async def on_support_button(message: Message) -> None:
    """Кнопка нижнего меню «Поддержка»."""
    await message.answer(support_text(settings.support_contact))


@router.callback_query(F.data == "trial")
async def on_trial(callback: CallbackQuery, backend: BackendClient) -> None:
    """Inline-кнопка «Попробовать бесплатно»: выдаёт пробный период."""
    try:
        sub = await backend.start_trial(callback.from_user.id)

    except TrialAlreadyUsed:
        await callback.message.answer(TRIAL_ALREADY_USED)
    except BackendError as e:
        logger.warning("start_trial failed for %s: %r", callback.from_user.id, e)
        await callback.message.answer(UNAVAILABLE)

    else:
        await callback.message.answer(f"{TRIAL_ACTIVATED}\n\n{format_subscription(sub)}")

    finally:
        await callback.answer()


@router.callback_query(F.data == "subscription")
async def on_subscription(callback: CallbackQuery, backend: BackendClient) -> None:
    """Inline-кнопка «Моя подписка» (остаётся в старых сообщениях бота)."""
    try:
        await show_subscription(callback.message, backend, callback.from_user.id)
    finally:
        await callback.answer()


@router.callback_query(F.data == "buy")
async def on_buy(callback: CallbackQuery, backend: BackendClient) -> None:
    """Inline-кнопка «Купить» (остаётся в старых сообщениях бота)."""
    try:
        await show_plans(callback.message, backend, callback.from_user.id)
    finally:
        await callback.answer()


@router.callback_query(F.data.startswith("plan:"))
async def on_plan(callback: CallbackQuery, backend: BackendClient) -> None:
    """Создаёт платёж за выбранный тариф и присылает кнопку «Оплатить».

    Название и цену берём из свежего списка тарифов бэкенда, а не из callback_data:
    в нём только код тарифа, а цену нельзя доверять данным из кнопки.
    """
    code = callback.data.removeprefix("plan:")
    try:
        plans = await backend.get_plans()
        plan = next((p for p in plans if p.code == code), None)
        if plan is None:
            await callback.message.answer(NO_SUCH_PLAN)
            return

        payment = await backend.create_payment(callback.from_user.id, plan.code)
    except BackendError as e:
        logger.warning("create_payment failed for %s: %r", callback.from_user.id, e)
        await callback.message.answer(UNAVAILABLE)
    else:
        await callback.message.answer(
            plan_summary(plan.title, plan.price_rub),
            reply_markup=pay_button(payment.confirmation_url),
        )
    finally:
        await callback.answer()
