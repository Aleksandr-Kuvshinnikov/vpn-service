"""Ручной сценарий: smoke-проверка `RemnawaveClient` против реальной панели.

Создаёт в панели пользователя `test_backend_1`, поэтому повторный запуск
упадёт на первом шаге с `RemnawaveConflict`, пока пользователь не удалён.
"""

import asyncio
from datetime import UTC, datetime, timedelta

from app.core.config import settings
from app.integrations.remnawave.client import RemnawaveClient, create_remnawave_http
from app.integrations.remnawave.exceptions import RemnawaveConflict

USERNAME = "test_backend_1"


async def main() -> None:
    """Последовательно проверяет основные методы клиента и печатает результаты.

    Шаги: создание, повторное создание (должен быть конфликт), поиск по
    username, продление на 7 дней, отключение.
    """
    async with create_remnawave_http(settings) as http:
        client = RemnawaveClient(http)
        squads = [settings.remnawave_squad_uuid]
        expire_at = datetime.now(UTC) + timedelta(days=1)

        # 1. создать
        user = await client.create_user(USERNAME, expire_at, squads)
        print("1. created:")
        print("   id:", user.id)
        print("   short_uuid:", user.short_uuid)
        print("   status:", user.status)
        print("   expire_at:", user.expire_at)
        print("   subscription_url:", user.subscription_url)

        # 2. повторное создание → конфликт
        try:
            await client.create_user(USERNAME, expire_at, squads)
            print("2. ❌ conflict NOT raised")
        except RemnawaveConflict as e:
            print("2. conflict OK:", e)

        # 3. найти по username
        found = await client.get_user_by_username(USERNAME)
        print("3. found by username, id:", found.id, "| same:", found.id == user.id)

        # 4. продлить на 7 дней
        extended = await client.extend(user.id, 7)
        print("4. extended, expire_at:", extended.expire_at)
        print("   delta:", extended.expire_at - user.expire_at)

        # 5. отключить
        await client.disable(user.id)
        after = await client.get_user(user.id)
        print("5. disabled, status:", after.status)


if __name__ == "__main__":
    asyncio.run(main())
