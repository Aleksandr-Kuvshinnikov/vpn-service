"""Ручной сценарий: проверяет, как панель ведёт себя при истечении и возобновлении подписки.

Запускается вручную против реальной панели и создаёт там пользователя `test_expired`.
"""

import asyncio
from datetime import UTC, datetime, timedelta

from app.core.config import settings  # импортируй так же, как в try_remnawave.py
from app.integrations.remnawave.client import RemnawaveClient, create_remnawave_http
from app.integrations.remnawave.exceptions import RemnawaveConflict

USERNAME = "test_expired"


async def wait_status(
    client: RemnawaveClient, user_id: int, expected: str, max_wait: int = 120
) -> str:
    """Опрашивает панель каждые 10 секунд, пока статус не станет expected.

    Нужен, потому что панель обновляет статус с задержкой, а не в момент
    изменения `expire_at`. Прогресс печатается в консоль.

    Args:
        client: Клиент Remnawave.
        user_id: ID пользователя в панели.
        expected: Статус, которого нужно дождаться (например, `EXPIRED`).
        max_wait: Сколько секунд ждать максимум.

    Returns:
        Последний полученный статус; он может отличаться от `expected`,
        если время ожидания вышло.
    """
    for waited in range(0, max_wait + 1, 10):
        u = await client.get_user(user_id)
        print(f"  [{waited:>3}s] status={u.status} expire_at={u.expire_at}")
        if u.status == expected:
            return u.status
        await asyncio.sleep(10)
    return u.status


async def main() -> None:
    """Прогоняет сценарий истечения подписки и её возобновления.

    Шаги: создать (или найти) тестового пользователя, поставить срок на
    минуту вперёд и дождаться EXPIRED, затем выставить срок в будущее и
    проверить, что панель сама вернула статус ACTIVE. Это подтверждает
    ветку «подписка истекла» из `SubscriptionService.grant_access`.
    """
    http = create_remnawave_http(settings)
    client = RemnawaveClient(http)
    now = datetime.now(UTC)

    try:
        # 1. Создаём или находим тестового пользователя
        try:
            u = await client.create_user(
                USERNAME, now + timedelta(days=1), [settings.remnawave_squad_uuid]
            )
            print(f"created id={u.id}")
        except RemnawaveConflict:
            u = await client.get_user_by_username(USERNAME)
            print(f"exists id={u.id}")

        # 2. Ставим дату в прошлое, как будто подписка истекла
        await client.update_expire_at(u.id, now + timedelta(minutes=1))
        print("expire_at -> через 1 мин, ждём EXPIRED...")
        st = await wait_status(client, u.id, "EXPIRED", max_wait=240)

        # 3. Ветка 3 из _grant_access: истёкшая подписка продлевается от now
        new_expire = datetime.now(UTC) + timedelta(days=5)
        await client.update_expire_at(u.id, new_expire)
        print("expire_at -> now+5d, ждём ACTIVE...")
        st = await wait_status(client, u.id, "ACTIVE")

        final = await client.get_user(u.id)
        delta = final.expire_at - datetime.now(UTC)
        print(f"\nfinal status={final.status}, осталось ~{delta.days} д")
        if st != "ACTIVE":
            print("!!! Статус сам не вернулся в ACTIVE -> нужен 'status': 'ACTIVE' в PATCH")
    finally:
        await http.aclose()


if __name__ == "__main__":
    asyncio.run(main())
