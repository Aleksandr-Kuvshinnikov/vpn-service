"""Все тексты бота в одном месте.

Бот работает в HTML-режиме, поэтому всё, что пришло извне (имя пользователя,
контакт поддержки, ссылка подписки, названия тарифов), экранируется через
`html.escape`: иначе имя вида `<b>` сломало бы разметку сообщения.
"""

from datetime import datetime
from html import escape

from tg_bot.backend.schemas import Plan, Subscription

# Условия, которые бот называет пользователю. Должны совпадать с настройками бэкенда
# (trial_days и device_limit): бот не знает их заранее, а приветствие показывается до
# первого запроса подписки. Любые другие цифры (пользователи, локации, скорость) не пишем.
TRIAL_DAYS = 5
DEVICE_LIMIT = 3

# ── Подписи inline-кнопок. Одни и те же константы используются в клавиатурах ──
BTN_CONNECT = "🔌 Подключиться"
BTN_MY_SUB = "👤 Моя подписка"
BTN_PLANS = "💳 Тарифы"
BTN_HELP = "❓ Помощь"
BTN_DOCS = "📄 Документы"
BTN_OFFER = "Публичная оферта"
BTN_PRIVACY = "Политика конфиденциальности"
BTN_TRIAL = "🎁 Попробовать бесплатно"
BTN_MY_KEY = "🔑 Мой ключ"
BTN_RENEW = "💳 Продлить"
BTN_RESET = "🔌 Отключить все устройства"
BTN_BACK = "⬅️ Назад"
BTN_REFRESH = "🔄 Обновить"
BTN_YES = "✅ Да"
BTN_NO = "❌ Нет"
BTN_DOWNLOAD = "📲 Скачать приложение"
BTN_PAY = "Оплатить"
BTN_DL_INCY_IOS = "🍎 Incy — iPhone / iPad (App Store)"
BTN_DL_INCY_ANDROID = "🤖 Incy — Android (Google Play)"
BTN_DL_IOS = "🍎 Happ — iOS / macOS (App Store)"
BTN_DL_ANDROID = "🤖 Happ — Android (Google Play)"
BTN_DL_APK = "📦 Happ — Android (APK с GitHub)"
BTN_DL_WINDOWS = "🪟 Happ — Windows"
BTN_DL_SITE = "🌐 Все платформы — happ.su"
BTN_DL_APPS = "📖 Если приложения нет в App Store"

# Подписи старого нижнего (reply) меню. Оно убрано, но у старых пользователей клавиатура
# ещё висит в чате: нажатие на неё приходит боту обычным текстом, и мы её снимаем.
LEGACY_REPLY_BUTTONS = ("📄 Моя подписка", "💳 Тарифы", "❓ Как подключить", "💬 Поддержка")

# ── Команды бота (регистрируются через set_my_commands) ──
COMMANDS = (
    ("start", "Запустить бота"),
    ("menu", "Главное меню"),
)

# ── Ссылки на приложения: Incy (App Store и поиск в Google Play), Happ (источник: happ.su) ──
INCY_IOS_URL = "https://apps.apple.com/app/incy/id6756943388"
INCY_ANDROID_URL = "https://play.google.com/store/search?q=incy&c=apps"
APPS_PAGE_URL = "https://makefuture.space/apps"
HAPP_IOS_URL = "https://apps.apple.com/us/app/happ-proxy-utility/id6504287215"
HAPP_ANDROID_URL = "https://play.google.com/store/apps/details?id=com.happproxy"
HAPP_ANDROID_APK_URL = (
    "https://github.com/Happ-proxy/happ-android/releases/latest/download/Happ.apk"
)
HAPP_WINDOWS_URL = (
    "https://github.com/Happ-proxy/happ-desktop/releases/latest/download/setup-Happ.x64.exe"
)
HAPP_SITE_URL = "https://www.happ.su"

SERVERS_HINT = (
    "💡 В приложении для каждой страны два сервера. "
    "Если сервер 1 не подключается или тормозит — выберите сервер 2."
)

HOWTO = (
    "❓ <b>Как подключить</b>\n"
    "\n"
    "1️⃣ Установите приложение:\n"
    f'• iPhone / iPad: <a href="{INCY_IOS_URL}">Incy</a> (основной вариант) или '
    f'<a href="{HAPP_IOS_URL}">Happ Plus / Happ Lite</a> из App Store. '
    f'Если приложений нет — <a href="{APPS_PAGE_URL}">инструкция</a>\n'
    f'• Android: <a href="{INCY_ANDROID_URL}">Incy</a> или '
    f'<a href="{HAPP_ANDROID_URL}">Happ</a> из Google Play '
    f'(если Google Play недоступен — <a href="{HAPP_ANDROID_APK_URL}">APK Happ с GitHub</a>)\n'
    f'• Windows / macOS: Incy или Happ, свежие версии — <a href="{HAPP_SITE_URL}">happ.su</a>\n'
    "\n"
    "2️⃣ Получите подписку здесь, в боте: «🎁 Попробовать бесплатно» или «💳 Тарифы».\n"
    "3️⃣ Откройте «🔑 Мой ключ» и скопируйте ссылку (нажмите на неё).\n"
    "4️⃣ В приложении нажмите «+» и вставьте ссылку из буфера обмена.\n"
    "5️⃣ Выберите сервер и нажмите кнопку подключения.\n"
    "\n"
    f"{SERVERS_HINT}"
)

DOWNLOAD_TEXT = (
    "📲 <b>Скачать приложение</b>\n"
    "\n"
    "Подходят Incy и Happ. Выберите приложение и платформу. Если приложения нет в "
    "App Store вашего региона, откройте инструкцию."
)

UNAVAILABLE = "Сервис временно недоступен, попробуйте позже"
TRIAL_ALREADY_USED = "Вы уже использовали пробный период"
TRIAL_ACTIVATED = "🎁 Пробный период активирован!"
CHOOSE_PLAN = "Выберите тариф:"
DOCS_TEXT = "📄 <b>Документы</b>\n\nУсловия использования сервиса и обработки данных:"
PAYMENTS_SOON = "⏳ Оплата скоро появится"
NO_SUCH_PLAN = "Такого тарифа нет, откройте «💳 Тарифы» заново"

# Короткие всплывающие подсказки (callback.answer(text)).
TOAST_REFRESHED = "Обновлено"
TOAST_UP_TO_DATE = "Данные актуальны"
TOAST_DEVICES_RESET = "Все устройства отключены"


def format_date(value: datetime) -> str:
    """Форматирует дату в виде ДД.ММ.ГГГГ (так её привыкли читать пользователи)."""
    return value.strftime("%d.%m.%Y")


def is_active(sub: Subscription) -> bool:
    """Подписка действует: статус ACTIVE и срок ещё не вышел."""
    return sub.status == "ACTIVE" and sub.days_left > 0


def welcome_new(name: str) -> str:
    """Приветствие для нового пользователя: что даёт пробный период.

    Args:
        name: Имя пользователя из Telegram; приходит извне, поэтому экранируется.

    Returns:
        Текст в HTML-разметке.
    """
    return (
        f"Привет, {escape(name)} 👋\n"
        "Попробуй Climb <u>бесплатно</u>!\n"
        "\n"
        "✨ <b>Что ты получишь:</b>\n"
        f"✅ <i>{TRIAL_DAYS} дней бесплатно</i>\n"
        f"✅ <i>Безлимитный трафик, до {DEVICE_LIMIT} устройств</i>\n"
        "✅ <i>Подключение с телефона и компьютера</i>\n"
        "✅ <i>Простое подключение через Incy или Happ</i>\n"
        "\n"
        "Нажми «Попробовать бесплатно» 👇"
    )


def menu_text(name: str, sub: Subscription | None, trial_available: bool) -> str:
    """Текст главного меню: приветствие и одна строка о состоянии подписки.

    Args:
        name: Имя пользователя из Telegram; приходит извне, поэтому экранируется.
        sub: Подписка пользователя или None, если её нет.
        trial_available: Пробный период ещё не использован.

    Returns:
        Текст в HTML-разметке.
    """
    greeting = f"👋 Привет, {escape(name)}\n\n"

    if sub is not None and is_active(sub):
        return f"{greeting}✅ Подписка активна до {format_date(sub.expire_at)}"

    if sub is not None:
        ended = format_date(sub.expire_at)
        return f"{greeting}⌛ Подписка закончилась {ended} — продлите её в «Тарифах»"

    if trial_available:
        return f"{greeting}➖ Подписки нет — попробуйте бесплатно {TRIAL_DAYS} дней"

    return f"{greeting}➖ Подписки нет — выберите тариф"


def no_subscription_text(trial_available: bool) -> str:
    """Экран для тех, у кого нет подписки: что можно сделать.

    Args:
        trial_available: Пробный период ещё не использован.

    Returns:
        Текст в HTML-разметке.
    """
    if trial_available:
        return (
            f"У вас пока нет подписки.\n\nПопробуйте бесплатно {TRIAL_DAYS} дней "
            "или выберите тариф."
        )

    return "У вас пока нет подписки.\n\nВыберите тариф, чтобы подключиться."


def subscription_text(telegram_id: int, sub: Subscription) -> str:
    """Экран «Моя подписка»: ID, тариф, срок, остаток дней и устройства.

    Args:
        telegram_id: Telegram ID пользователя (показывается, чтобы назвать его поддержке).
        sub: Подписка пользователя.

    Returns:
        Текст в HTML-разметке.
    """
    label = "🔑 Активна до" if is_active(sub) else "⌛ Закончилась"
    return (
        f"Ваш ID: <code>{telegram_id}</code>\n"
        f"Тариф: <b>{escape(sub.plan_title)}</b>\n"
        f"{label}: {format_date(sub.expire_at)}\n"
        f"⏳ Осталось: {sub.days_left} дн.\n"
        f"📱 Устройства: {sub.devices_used} из {sub.device_limit}"
    )


def key_text(sub: Subscription) -> str:
    """Экран «Мой ключ»: ссылка подписки и короткая инструкция по приложению.

    Args:
        sub: Подписка пользователя.

    Returns:
        Текст в HTML-разметке; ссылка в `<code>`, чтобы по нажатию она копировалась.
    """
    text = (
        "🔑 <b>Мой ключ</b>\n"
        "\n"
        f"<code>{escape(sub.subscription_url)}</code>\n"
        "\n"
        "Как добавить в приложение (Incy или Happ):\n"
        "1️⃣ Скопируйте ключ (нажмите на него).\n"
        "2️⃣ В приложении нажмите «+» и вставьте ссылку из буфера обмена.\n"
        "3️⃣ Выберите сервер и подключитесь.\n"
        "\n"
        f"{SERVERS_HINT}"
    )
    if not is_active(sub):
        text += "\n\n⌛ Подписка закончилась — продлите её в «Тарифах», иначе ключ не заработает."
    return text


def reset_confirm_text(limit: int) -> str:
    """Вопрос перед отключением всех устройств.

    Args:
        limit: Сколько устройств разрешено пользователю.

    Returns:
        Текст в HTML-разметке.
    """
    return (
        "🔌 <b>Отключить все устройства?</b>\n"
        "\n"
        "Подписка и срок останутся прежними, но устройства придётся подключить заново "
        f"(всего можно подключить до {limit})."
    )


def help_text(contact: str) -> str:
    """Экран «Помощь»: инструкция по подключению и контакт поддержки.

    Args:
        contact: Контакт поддержки из настроек (например, `@your_support`).

    Returns:
        Текст в HTML-разметке.
    """
    return f"{HOWTO}\n\n{support_text(contact)}"


def support_text(contact: str) -> str:
    """Текст о поддержке.

    Args:
        contact: Контакт поддержки из настроек (например, `@your_support`).

    Returns:
        Текст в HTML-разметке.
    """
    return f"💬 По любым вопросам пишите: {escape(contact)}"


def offer_line(offer_url: str | None) -> str:
    """Строка под ценами: оплата означает согласие с офертой.

    Args:
        offer_url: Ссылка на пользовательское соглашение или None, если она не задана.

    Returns:
        Текст в HTML-разметке с пустой строкой в начале или пустая строка без ссылки.
    """
    if not offer_url:
        return ""

    link = f'<a href="{escape(offer_url)}">публичной оферты</a>'
    return f"\n\nОплачивая, вы принимаете условия {link}"


def choose_plan_text(offer_url: str | None) -> str:
    """Экран выбора тарифа с оплатой: заголовок и строка про оферту.

    Args:
        offer_url: Ссылка на пользовательское соглашение или None.

    Returns:
        Текст в HTML-разметке.
    """
    return f"{CHOOSE_PLAN}{offer_line(offer_url)}"


def plans_soon_text(plans: list[Plan], offer_url: str | None = None) -> str:
    """Экран «Тарифы» при выключенной оплате: цены и надпись, что оплата скоро появится.

    Args:
        plans: Тарифы от бэкенда; названия приходят извне, поэтому экранируются.
        offer_url: Ссылка на пользовательское соглашение или None.

    Returns:
        Текст в HTML-разметке.
    """
    prices = "\n".join(f"• {escape(p.title)} — {p.price_rub} ₽" for p in plans)
    return f"💳 <b>Тарифы</b>\n\n{prices}\n\n{PAYMENTS_SOON}{offer_line(offer_url)}"


def plan_summary(title: str, price_rub: int) -> str:
    """Текст над кнопкой «Оплатить»: выбранный тариф и цена.

    Args:
        title: Название тарифа из бэкенда; приходит извне, поэтому экранируется.
        price_rub: Цена в рублях.

    Returns:
        Текст в HTML-разметке.
    """
    return f"Тариф «{escape(title)}» — {price_rub} ₽"
