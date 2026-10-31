"""Общие настройки тестов: переменные окружения и вспомогательные заглушки.

Тесты не обращаются ни к БД, ни к панели Remnawave, ни к платёжкам: всё внешнее заменено
заглушками. Окружение задаётся до импорта `app.*`, потому что `Settings()` читается при импорте.
"""

import os

# Принудительно (а не setdefault): значения из локального .env не должны влиять на тесты.
for key, value in {
    "DB_HOST": "localhost",
    "DB_USER": "test",
    "DB_PASSWORD": "test",
    "DB_NAME": "test",
    "JWT_SECRET": "test-secret",
    "JWT_ALGORITHM": "HS256",
    "ACCESS_TOKEN_TTL_MINUTES": "15",
    "REFRESH_TOKEN_TTL_DAYS": "30",
    "REMNAWAVE_BASE_URL": "https://panel.invalid",
    "REMNAWAVE_API_TOKEN": "test-token",
    "REMNAWAVE_SQUAD_UUID": "00000000-0000-0000-0000-000000000000",
    "INTERNAL_API_TOKEN": "test-internal",
    "PAYMENT_PROVIDER": "fake",
    "BOT_TOKEN": "test-bot-token",
    "ROLLYPAY_API_KEY": "",
    "ROLLYPAY_SIGNING_SECRET": "",
    "ROLLYPAY_TEST": "false",
}.items():
    os.environ[key] = value
