"""Значения callback_data для inline-кнопок.

Вынесены в одно место, потому что одни и те же строки нужны и клавиатурам (что отправить
при нажатии), и хендлерам (на что реагировать). Telegram ограничивает callback_data
64 байтами. Старые значения не меняются: кнопки из прежних сообщений лежат в чатах.
"""

CB_MENU = "menu"
CB_CONNECT = "connect"
CB_MY_SUB = "mysub"
CB_REFRESH_SUB = "mysub:refresh"
CB_KEY = "key"
CB_PLANS = "plans"
CB_HELP = "help"
CB_DOCS = "docs"
CB_TRIAL = "trial"
CB_RESET = "reset"
CB_RESET_YES = "reset:yes"
CB_DOWNLOAD = "download"
CB_PLAN_PREFIX = "plan:"
# Выбор способа оплаты: «paym:<способ>:<код тарифа>», например «paym:sbp:1m» (до 64 байт).
CB_PAY_METHOD_PREFIX = "paym:"
# «Не получилось оплатить?»: «payfail:<код тарифа>» — назад к выбору способа.
CB_PAY_FAILED_PREFIX = "payfail:"
CB_HOWTO = "howto"
# Инструкция по платформе: «howto:android», «howto:ios», «howto:windows».
CB_HOWTO_PREFIX = "howto:"
CB_DEVICES = "devices"
CB_SUPPORT = "support"
CB_BONUS = "bonus"
CB_BONUS_CHECK = "bonus:check"

# Кнопки из прежних сообщений бота (до перехода на единое меню) всё ещё лежат в чатах.
CB_LEGACY_SUBSCRIPTION = "subscription"
CB_LEGACY_BUY = "buy"
