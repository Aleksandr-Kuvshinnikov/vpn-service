"""Все тексты бота в одном месте: экраны, кнопки, команды, профиль.

Правила оформления (одни на весь бот):
* экран = жирный заголовок с одним эмодзи → пустая строка → 2–4 короткие строки → второстепенное
  в `<blockquote>` (длинное — в `<blockquote expandable>`);
* на кнопке не больше одного эмодзи, подписи короткие; «Назад» везде одинаковая и без эмодзи;
* предупреждения показываются только когда актуальны, одной строкой;
* тексты идут подписью к баннеру, поэтому каждый короче 1024 символов (`CAPTION_MAX_LEN`).

Бот работает в HTML-режиме, поэтому всё, что пришло извне (имя пользователя, контакт поддержки,
ссылка подписки, названия тарифов), экранируется через `html.escape`.
"""

from datetime import UTC, datetime
from html import escape

from tg_bot.backend.schemas import Plan, Stats, Subscription

# Условия, которые бот называет пользователю. Должны совпадать с настройками бэкенда
# (TRIAL_DAYS, DEVICE_LIMIT, CHANNEL_BONUS_DAYS): бот узнаёт их не раньше первого запроса.
TRIAL_DAYS = 5
DEVICE_LIMIT = 3
BONUS_DAYS = 5

# Подпись к фото в Telegram — до 1024 символов.
CAPTION_MAX_LEN = 1024
# За сколько дней до конца подписки напоминать о продлении.
EXPIRES_SOON_DAYS = 3

# ── Эмодзи экранов (по одному на экран, см. docs/deploy.md → «Бот») ──
E_HOME = "🏠"
E_TRIAL = "🎁"
E_PLANS = "💳"
E_PAID = "✅"
E_SUB = "👤"
E_KEY = "🔑"
E_HOWTO = "📲"
E_DEVICES = "📱"
E_SUPPORT = "💬"
E_DOCS = "📄"
E_WARN = "⚠️"
E_STATS = "📊"

# ── Кнопки ──
BTN_BACK = "‹ Назад"
BTN_MENU = f"{E_HOME} Меню"
BTN_KEY = f"{E_KEY} Мой ключ"
BTN_SUB = f"{E_SUB} Подписка"
BTN_PLANS = f"{E_PLANS} Тарифы"
BTN_RENEW = f"{E_PLANS} Продлить"
BTN_CHOOSE_PLAN = f"{E_PLANS} Выбрать тариф"
BTN_HOWTO = f"{E_HOWTO} Как подключить"
BTN_SUPPORT = f"{E_SUPPORT} Поддержка"
BTN_DOCS = f"{E_DOCS} Документы"
BTN_TRIAL = f"{E_TRIAL} Попробовать бесплатно"
BTN_BONUS = f"{E_TRIAL} +{BONUS_DAYS} дней за подписку"
BTN_DEVICES = f"{E_DEVICES} Устройства"
BTN_FREE_SLOT = f"{E_DEVICES} Освободить место"
BTN_COPY_KEY = "📋 Скопировать ключ"
BTN_PAY = "Оплатить"
BTN_PAY_FAILED = "Не получилось оплатить?"
BTN_RESET_ALL = "Отключить все"
BTN_RESET_CONFIRM = "Отключить"
BTN_CANCEL = "Отмена"
BTN_WRITE_SUPPORT = "Написать в поддержку"
BTN_OPEN_CHANNEL = "Открыть канал"
BTN_CHECK_SUB = "Проверить подписку"
BTN_OFFER = "Публичная оферта"
BTN_PRIVACY = "Политика конфиденциальности"
BTN_ANDROID = "Android"
BTN_IOS = "iPhone"
BTN_WINDOWS = "Windows"
BTN_DL_HAPP = "Скачать Happ"
BTN_DL_APK = "APK"
BTN_DL_INCY = "Incy"
BTN_NO_APPSTORE = "Нет в App Store"
PAY_METHOD_BUTTONS = {"sbp": "СБП", "card": "Картой", "sberpay": "SberPay"}

# Подписи старого нижнего (reply) меню: у старых пользователей клавиатура ещё висит в чате.
LEGACY_REPLY_BUTTONS = (
    "📄 Моя подписка",
    "💳 Тарифы",
    "❓ Как подключить",
    "💬 Поддержка",
)

# ── Профиль бота (выставляется при старте через setMy*) ──
BOT_NAME = "Climb"
BOT_SHORT_DESCRIPTION = (
    f"Подключение к удалённым серверам. {TRIAL_DAYS} дней бесплатно, до {DEVICE_LIMIT} устройств."
)
BOT_DESCRIPTION = (
    "Climb — подключение к удалённым серверам.\n"
    f"{TRIAL_DAYS} дней бесплатно, до {DEVICE_LIMIT} устройств, телефон и компьютер.\n"
    "Нажмите «Запустить», чтобы получить ключ."
)
COMMANDS = (
    ("start", "Запустить бота"),
    ("menu", "Главное меню"),
    ("key", "Мой ключ"),
    ("help", "Как подключить"),
)

# ── Ссылки на приложения ──
INCY_IOS_URL = "https://apps.apple.com/app/incy/id6756943388"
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

# ── Короткие всплывающие подсказки (callback.answer) ──
TOAST_DEVICES_RESET = "Устройства отключены"
TOAST_BONUS_DONE = f"Готово, +{BONUS_DAYS} дней 🎉"
TOAST_BONUS_NOT_SUBSCRIBED = "Сначала подпишитесь на канал"

# ── Статичные экраны ──
ERROR_TEXT = (
    f"{E_WARN} <b>Не получилось</b>\n\nСервис временно недоступен. Попробуйте через минуту."
)
NO_SUCH_PLAN_TEXT = f"{E_WARN} <b>Тариф не найден</b>\n\nОткройте тарифы заново."
PAYMENT_FAILED_TEXT = (
    f"{E_WARN} <b>Платёж не создан</b>\n\nПопробуйте ещё раз или выберите другой способ."
)
TRIAL_USED_TEXT = f"{E_TRIAL} <b>Пробный период</b>\n\nВы уже использовали пробный период."
DOCS_TEXT = f"{E_DOCS} <b>Документы</b>\n\nУсловия сервиса и обработки данных."
HOWTO_TEXT = f"{E_HOWTO} <b>Как подключить</b>\n\nВыберите устройство."
RESET_CONFIRM_TEXT = (
    f"{E_DEVICES} <b>Отключить все устройства?</b>\n\n"
    "Подписка и срок не изменятся. Устройства нужно будет подключить заново."
)
BONUS_ALREADY_TEXT = f"{E_TRIAL} <b>Бонус</b>\n\nВы уже получили +{BONUS_DAYS} дней за подписку."
BONUS_UNAVAILABLE_TEXT = f"{E_TRIAL} <b>Бонус</b>\n\nБонус пока недоступен."
PAYMENTS_SOON_LINE = "Оплата скоро появится."

HOWTO_STEPS = (
    "1. Установите приложение Happ.\n"
    "2. Скопируйте ключ в разделе «Мой ключ».\n"
    "3. В Happ нажмите «+» и вставьте ключ.\n"
    "4. Выберите сервер и подключитесь."
)
SERVER_HINT = "Сервер не подключается — выберите другой из списка."
HOWTO_PLATFORMS = {
    "android": (
        "Android",
        f"Нет Google Play — скачайте APK.\n{SERVER_HINT}",
    ),
    "ios": (
        "iPhone",
        "Happ нет в вашем App Store — поставьте Incy или создайте Apple ID другого "
        f"региона, например Казахстана (инструкция по кнопке).\n{SERVER_HINT}",
    ),
    "windows": (
        "Windows",
        f'macOS и другие платформы — на <a href="{HAPP_SITE_URL}">happ.su</a>.\n{SERVER_HINT}',
    ),
}


def format_date(value: datetime) -> str:
    """ДД.ММ для дат текущего года, иначе ДД.ММ.ГГГГ."""
    if value.year == datetime.now(UTC).year:
        return value.strftime("%d.%m")
    return value.strftime("%d.%m.%Y")


def days_word(n: int) -> str:
    """«1 день», «2 дня», «5 дней»."""
    mod10, mod100 = n % 10, n % 100
    if mod10 == 1 and mod100 != 11:
        word = "день"
    elif 2 <= mod10 <= 4 and not 12 <= mod100 <= 14:
        word = "дня"
    else:
        word = "дней"
    return f"{n} {word}"


def is_active(sub: Subscription) -> bool:
    """Подписка действует: статус ACTIVE и срок ещё не вышел."""
    return sub.status == "ACTIVE" and sub.days_left > 0


def devices_full(sub: Subscription) -> bool:
    """Все места под устройства заняты."""
    return sub.device_limit > 0 and sub.devices_used >= sub.device_limit


def expires_soon(sub: Subscription) -> bool:
    """Подписка действует, но кончается через `EXPIRES_SOON_DAYS` дней или раньше."""
    return is_active(sub) and sub.days_left <= EXPIRES_SOON_DAYS


def warning_line(sub: Subscription) -> str:
    """Одна строка предупреждения или пустая строка, если предупреждать не о чем.

    Порядок важности: занятые места (ключ не заработает на новом устройстве), затем
    скорое окончание. Об истёкшей подписке говорит сама строка статуса.
    """
    if devices_full(sub):
        return f"{E_WARN} Все {sub.device_limit} места заняты, новое устройство не подключится."
    if expires_soon(sub):
        return f"{E_WARN} Подписка закончится через {days_word(sub.days_left)}."
    return ""


def warning_action(sub: Subscription) -> str | None:
    """Какую кнопку действия поставить первой: «free_slot», «renew» или None."""
    if devices_full(sub):
        return "free_slot"
    if not is_active(sub) or expires_soon(sub):
        return "renew"
    return None


def status_line(sub: Subscription) -> str:
    """«Активна до 26.12, осталось 45 дней» или «Закончилась 26.12»."""
    if is_active(sub):
        return f"Активна до {format_date(sub.expire_at)}, осталось {days_word(sub.days_left)}."
    return f"Закончилась {format_date(sub.expire_at)}."


def _screen(emoji: str, title: str, *lines: str, quote: str = "", expandable: bool = False) -> str:
    """Собирает экран по общему шаблону; пустые строки в `lines` пропускаются."""
    body = "\n".join(line for line in lines if line)
    text = f"{emoji} <b>{title}</b>\n\n{body}"
    if quote:
        tag = "blockquote expandable" if expandable else "blockquote"
        text += f"\n\n<{tag}>{quote}</blockquote>"
    return text


# ── Экраны ──


def start_text(name: str) -> str:
    """Стартовый экран нового пользователя (имя приходит извне — экранируется)."""
    return _screen(
        "👋",
        f"Здравствуйте, {escape(name)}",
        "Climb — подключение к удалённым серверам.",
        f"Попробуйте бесплатно {days_word(TRIAL_DAYS)}.",
        quote=f"До {DEVICE_LIMIT} устройств, безлимитный трафик, телефон и компьютер.",
    )


def menu_text(sub: Subscription | None, trial_available: bool) -> str:
    """Главное меню: одна строка о состоянии подписки."""
    if sub is not None:
        line = "Подписка " + status_line(sub).lower()
    elif trial_available:
        line = f"Подписки пока нет. Попробуйте бесплатно {days_word(TRIAL_DAYS)}."
    else:
        line = "Подписки пока нет."
    return _screen(E_HOME, "Главное меню", line)


def no_subscription_text(trial_available: bool) -> str:
    """Экран «Подписки нет» при входе в «Мой ключ» или «Подписка»."""
    line = (
        f"Попробуйте бесплатно {days_word(TRIAL_DAYS)} или выберите тариф."
        if trial_available
        else "Выберите тариф, чтобы подключиться."
    )
    return _screen(E_SUB, "Подписки пока нет", line)


def trial_text(sub: Subscription) -> str:
    """Экран после включения пробного периода."""
    return _screen(
        E_TRIAL,
        "Пробный период включён",
        f"Действует до {format_date(sub.expire_at)}, {days_word(sub.days_left)}.",
        "Осталось добавить ключ в приложение.",
    )


def offer_quote(offer_url: str | None) -> str:
    """Цитата про оферту или пустая строка, если ссылка не задана."""
    if not offer_url:
        return ""
    return f'Оплачивая, вы принимаете условия <a href="{escape(offer_url)}">публичной оферты</a>.'


def plans_text(offer_url: str | None) -> str:
    """Экран «Тарифы» с кнопками тарифов."""
    return _screen(E_PLANS, "Тарифы", "Выберите срок подписки.", quote=offer_quote(offer_url))


def plans_soon_text(plans: list[Plan], offer_url: str | None = None) -> str:
    """Экран «Тарифы» при выключенной оплате: цены списком."""
    prices = "\n".join(f"{escape(p.title)} — {p.price_rub} ₽" for p in plans)
    return _screen(E_PLANS, "Тарифы", prices, PAYMENTS_SOON_LINE, quote=offer_quote(offer_url))


def plan_line(title: str, price_rub: int) -> str:
    """«1 месяц — 120 ₽»."""
    return f"{escape(title)} — {price_rub} ₽"


def method_text(title: str, price_rub: int) -> str:
    """Экран выбора способа оплаты."""
    return _screen(
        E_PLANS,
        "Оплата",
        plan_line(title, price_rub),
        "Выберите способ оплаты.",
        quote="Платёжная система добавляет комиссию около 6%.",
    )


def pay_text(title: str, price_rub: int) -> str:
    """Экран со ссылкой на оплату."""
    return _screen(
        E_PLANS, "Оплата", plan_line(title, price_rub), "После оплаты подписка включится сама."
    )


def subscription_text(telegram_id: int, sub: Subscription) -> str:
    """Экран «Моя подписка»: статус, устройства, предупреждение; тариф и ID в цитате."""
    return _screen(
        E_SUB,
        "Моя подписка",
        status_line(sub),
        f"Устройства: {sub.devices_used} из {sub.device_limit}.",
        warning_line(sub),
        quote=f"Тариф: {escape(sub.plan_title)}\nВаш ID: <code>{telegram_id}</code>",
    )


def key_text(sub: Subscription) -> str:
    """Экран «Мой ключ»: ключ в <code> (копируется нажатием) и одна подсказка."""
    warning = warning_line(sub)
    if not is_active(sub):
        warning = f"{E_WARN} Подписка закончилась, ключ не заработает без продления."
    return _screen(
        E_KEY,
        "Мой ключ",
        f"<code>{escape(sub.subscription_url)}</code>",
        "",
        "Нажмите на ключ, чтобы скопировать, и вставьте его в приложение.",
        warning,
    )


def howto_platform_text(platform: str) -> str:
    """Пошаговая инструкция для платформы («android», «ios», «windows»)."""
    title, quote = HOWTO_PLATFORMS[platform]
    return _screen(E_HOWTO, title, HOWTO_STEPS, quote=quote, expandable=True)


def devices_text(sub: Subscription) -> str:
    """Экран «Устройства»."""
    return _screen(
        E_DEVICES,
        "Устройства",
        f"Подключено {sub.devices_used} из {sub.device_limit}.",
        warning_line(sub) if devices_full(sub) else "",
        quote=(
            "Устройство занимает место при первом подключении. Чтобы освободить места, "
            "отключите все устройства и подключите нужные заново."
        ),
    )


def support_text(contact: str, telegram_id: int) -> str:
    """Экран «Поддержка» (контакт приходит из настроек — экранируется)."""
    return _screen(
        E_SUPPORT,
        "Поддержка",
        f"Напишите нам: {escape(contact)}. Ответим в чате.",
        quote=f"Назовите ваш ID: <code>{telegram_id}</code>",
    )


def bonus_text(channel: str, not_subscribed: bool = False) -> str:
    """Экран бонуса за подписку на канал."""
    return _screen(
        E_TRIAL,
        f"+{BONUS_DAYS} дней за подписку",
        f"Подпишитесь на канал {escape(channel)} и нажмите «{BTN_CHECK_SUB}».",
        f"Бонус добавится к подписке: +{days_word(BONUS_DAYS)}.",
        f"{E_WARN} {TOAST_BONUS_NOT_SUBSCRIBED}." if not_subscribed else "",
    )


def bonus_done_text(sub: Subscription) -> str:
    """Экран после выдачи бонуса."""
    return _screen(
        E_TRIAL,
        f"Готово, +{BONUS_DAYS} дней 🎉",
        f"Подписка активна до {format_date(sub.expire_at)}, осталось {days_word(sub.days_left)}.",
    )


def stats_text(stats: Stats) -> str:
    """Сводка для администратора (/stats)."""
    return _screen(
        E_STATS,
        "Статистика",
        f"Пользователей: {stats.users} (бот {stats.bot_users}, приложение {stats.app_users})",
        f"С аккаунтом в панели: {stats.with_panel_account}",
        f"Пробный период: {stats.trials}",
        f"Бонус за канал: {stats.channel_bonuses}",
    )
