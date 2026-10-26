"""Все тексты бота в одном месте.

Бот работает в HTML-режиме, поэтому всё, что пришло извне (имя пользователя,
контакт поддержки, ссылка подписки), экранируется через `html.escape`:
иначе имя вида `<b>` сломало бы разметку сообщения.
"""

from html import escape

from tg_bot.backend.schemas import Subscription

# Подписи кнопок нижнего меню. Одни и те же константы используются и в клавиатуре
# (keyboards.reply_menu), и в фильтрах хендлеров (F.text == BTN_...): текст кнопки
# приходит боту обычным сообщением, так что менять подпись нужно только здесь.
BTN_SUBSCRIPTION = "📄 Моя подписка"
BTN_PLANS = "💳 Тарифы"
BTN_HOWTO = "❓ Как подключить"
BTN_SUPPORT = "💬 Поддержка"

STATUS_TEXT = {
    "ACTIVE": "✅ Активна",
    "EXPIRED": "⌛ Истекла",
    "DISABLED": "⛔ Отключена",
    "LIMITED": "⚠️ Ограничена",
}

MENU_HINT = "Меню всегда под рукой — кнопки внизу 👇"

HOWTO = (
    "❓ <b>Как подключить</b>\n"
    "\n"
    "1️⃣ Установите приложение <b>Happ</b>:\n"
    '• iOS / macOS: <a href="https://apps.apple.com/us/app/happ-proxy-utility/id6504287215">'
    "App Store</a>\n"
    '• Android: <a href="https://play.google.com/store/apps/details?id=com.happproxy">'
    "Google Play</a> (если Google Play недоступен — "
    '<a href="https://github.com/Happ-proxy/happ-android/releases/latest/download/Happ.apk">'
    "APK с GitHub</a>)\n"
    '• Windows: <a href="https://github.com/Happ-proxy/happ-desktop/releases/latest/download/'
    'setup-Happ.x64.exe">установщик</a>\n'
    '• Все платформы и свежие версии: <a href="https://www.happ.su">happ.su</a> — если '
    "приложение не открывается в App Store вашего региона, смотрите варианты на сайте.\n"
    "\n"
    "2️⃣ Получите подписку здесь, в боте: «🎁 Попробовать бесплатно» или «💳 Тарифы».\n"
    "3️⃣ Откройте «📄 Моя подписка» и скопируйте ссылку (нажмите на неё).\n"
    "4️⃣ В Happ нажмите «+» → «Вставить из буфера».\n"
    "5️⃣ Выберите сервер и нажмите кнопку подключения."
)


def welcome_new(name: str) -> str:
    """Приветствие для нового пользователя: что даёт пробный период.

    Показывается вместе с inline-кнопкой «Попробовать бесплатно».

    Args:
        name: Имя пользователя из Telegram; приходит извне, поэтому экранируется.

    Returns:
        Текст в HTML-разметке.
    """
    return (
        f"Привет, {escape(name)} 👋\n"
        "Попробуй Climb VPN <u>бесплатно</u>!\n"
        "\n"
        "🔐 <b>Что ты получишь:</b>\n"
        "✅ <i>5 дней бесплатно, без ограничений</i>\n"
        "✅ <i>Безлимитный трафик</i>\n"
        "✅ <i>Работает на Wi-Fi и мобильном интернете</i>\n"
        "✅ <i>Подключение в одно нажатие через Happ</i>\n"
        "\n"
        "Нажми «Попробовать бесплатно» 👇"
    )


def welcome_back(name: str) -> str:
    """Короткое приветствие вернувшегося пользователя и подсказка про нижнее меню.

    Args:
        name: Имя пользователя из Telegram; приходит извне, поэтому экранируется.

    Returns:
        Текст в HTML-разметке.
    """
    return f"С возвращением, {escape(name)} 👋\n\n{MENU_HINT}"


def support_text(contact: str) -> str:
    """Текст раздела «Поддержка».

    Args:
        contact: Контакт поддержки из настроек (например, `@your_support`).

    Returns:
        Текст в HTML-разметке.
    """
    return f"По любым вопросам пишите: {escape(contact)}"


def format_subscription(sub: Subscription) -> str:
    """Собирает текст о подписке: статус, дата окончания и ссылка для Happ.

    Текст одинаков для пробного периода и купленной подписки, поэтому про триал
    здесь не говорится: «пробный период активирован» хендлер триала пишет сам.

    Args:
        sub: Подписка из бэкенда.

    Returns:
        Текст в HTML-разметке; ссылка в `<code>`, чтобы по нажатию она копировалась.
    """
    return (
        f"Статус: {STATUS_TEXT.get(sub.status, escape(sub.status))}\n"
        "\n"
        "\n"
        f"Подписка действует до {sub.expire_at.strftime('%d.%m.%Y')}\n"
        "Ваша ссылка на подписки:\n"
        f"<code>{escape(sub.subscription_url)}</code>\n"
        "скопируйте её и вставьте в Happ нажав + -> Вставить из буфера"
    )


UNAVAILABLE = "Сервис временно недоступен, попробуйте позже"
NO_SUBSCRIPTION = "У вас пока нет подписки. Оформите её в разделе «💳 Тарифы»."
TRIAL_ALREADY_USED = "Вы уже использовали пробный период"
TRIAL_ACTIVATED = "🎁 Пробный период активирован!"
CHOOSE_PLAN = "Выберите тариф:"
NO_SUCH_PLAN = "Такого тарифа нет, откройте «💳 Тарифы» заново"


def plan_summary(title: str, price_rub: int) -> str:
    """Текст над кнопкой «Оплатить»: выбранный тариф и цена.

    Args:
        title: Название тарифа из бэкенда; приходит извне, поэтому экранируется.
        price_rub: Цена в рублях.

    Returns:
        Текст в HTML-разметке.
    """
    return f"Тариф «{escape(title)}» — {price_rub} ₽"
