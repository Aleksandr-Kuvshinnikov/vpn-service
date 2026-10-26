import logging

from aiogram import F, Router
from aiogram.filters import CommandStart
from aiogram.types import CallbackQuery, Message

from tg_bot.backend.client import BackendClient
from tg_bot.backend.exceptions import (
    BackendError,
    SubscriptionNotFound,
    TrialAlreadyUsed,
)
from tg_bot.backend.schemas import Subscription
from tg_bot.keyboards import main_menu, pay_button, plans_menu

router = Router()
logger = logging.getLogger(__name__)
STATUS_TEXT = {
    "ACTIVE": "✅ Активна",
    "EXPIRED": "⌛ Истекла",
    "DISABLED": "⛔ Отключена",
    "LIMITED": "⚠️ Ограничена",
}


def format_subscription(sub: Subscription) -> str:
    """Собирает текст о подписке: статус, дата окончания и ссылка для Happ.

    Текст одинаков для пробного периода и купленной подписки, поэтому про триал
    здесь не говорится: «пробный период активирован» хендлер триала пишет сам.
    """
    return (
        f"Статус: {STATUS_TEXT.get(sub.status, sub.status)}\n"
        "\n"
        "\n"
        f"Подписка действует до {sub.expire_at.strftime('%d.%m.%Y')}\n"
        f"Ваша ссылка на подписки:\n"
        f"<code>{sub.subscription_url}</code>\n"
        f"скопируйте её и вставьте в Happ нажав + -> Вставить из буфера"
    )


@router.message(CommandStart())
async def cmd_start(message: Message, backend: BackendClient) -> None:

    try:
        user = await backend.register(message.from_user.id)

    except BackendError as e:
        logger.warning("register failed for %s: %r", message.from_user.id, e)
        await message.answer("Сервис временно недоступен, попробуйте позже")
        return

    await message.answer("Привет! Это Climb_vpn", reply_markup=main_menu(user))


@router.callback_query(F.data == "trial")
async def on_trial(callback: CallbackQuery, backend: BackendClient) -> None:

    try:
        sub = await backend.start_trial(callback.from_user.id)

    except TrialAlreadyUsed:
        await callback.message.answer(text="Вы уже использовали пробный период")
        return
    except BackendError as e:
        logger.warning("start_trial failed for %s: %r", callback.from_user.id, e)
        await callback.message.answer("Сервис временно недоступен, попробуйте позже")

    else:
        await callback.message.answer(
            "🎁 Пробный период активирован!\n\n" + format_subscription(sub)
        )

    finally:
        await callback.answer()


@router.callback_query(F.data == "subscription")
async def on_subscription(callback: CallbackQuery, backend: BackendClient) -> None:
    try:
        sub = await backend.get_subscription(callback.from_user.id)
    except SubscriptionNotFound:
        await callback.message.answer("У вас пока нет подписки. Нажмите /start")
    except BackendError as e:
        logger.warning("get_subscription failed for %s: %r", callback.from_user.id, e)
        await callback.message.answer("Сервис временно недоступен, попробуйте позже")
    else:
        await callback.message.answer(format_subscription(sub))

    finally:
        await callback.answer()


@router.callback_query(F.data == "buy")
async def on_buy(callback: CallbackQuery, backend: BackendClient) -> None:
    """Показывает список тарифов с ценами по кнопке «Купить»."""
    try:
        plans = await backend.get_plans()
    except BackendError as e:
        logger.warning("get_plans failed for %s: %r", callback.from_user.id, e)
        await callback.message.answer("Сервис временно недоступен, попробуйте позже")
    else:
        await callback.message.answer("Выберите тариф:", reply_markup=plans_menu(plans))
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
            await callback.message.answer("Такого тарифа нет, откройте «Купить» заново")
            return

        payment = await backend.create_payment(callback.from_user.id, plan.code)
    except BackendError as e:
        logger.warning("create_payment failed for %s: %r", callback.from_user.id, e)
        await callback.message.answer("Сервис временно недоступен, попробуйте позже")
    else:
        await callback.message.answer(
            f"Тариф «{plan.title}» — {plan.price_rub} ₽",
            reply_markup=pay_button(payment.confirmation_url),
        )
    finally:
        await callback.answer()
