"""Одноразовый скрипт: выставить лимит устройств (HWID) всем существующим пользователям панели.

Запуск из каталога backend/:
    python -m scripts.set_device_limit            # dry-run: только список, ничего не меняет
    python -m scripts.set_device_limit --apply    # применить к пользователям из списка

Лимит берётся из настройки `device_limit` (по умолчанию 3). Пользователи, у которых личный
лимит уже равен целевому, пропускаются. Ссылки подписок и ключи не печатаются.
"""

import argparse
import asyncio

from app.core.config import settings
from app.integrations.remnawave.client import RemnawaveClient, create_remnawave_http
from app.integrations.remnawave.schemas import RemnawaveUser

PAGE_SIZE = 100


async def fetch_all_users(client: RemnawaveClient) -> list[RemnawaveUser]:
    """Постранично забирает всех пользователей панели.

    Args:
        client: Клиент Remnawave.

    Returns:
        Все пользователи панели.
    """
    users: list[RemnawaveUser] = []
    while True:
        page, total = await client.list_users(start=len(users), size=PAGE_SIZE)
        users.extend(page)
        if not page or len(users) >= total:
            return users


async def main(apply: bool) -> None:
    """Печатает план изменений и, если указан `--apply`, применяет его.

    Args:
        apply: Применять ли изменения. Без флага скрипт ничего не меняет (dry-run).
    """
    target = settings.device_limit
    http = create_remnawave_http(settings)
    client = RemnawaveClient(http)

    try:
        users = await fetch_all_users(client)
        todo = [u for u in users if u.hwid_device_limit != target]

        print(f"Пользователей в панели: {len(users)}; целевой лимит: {target}")
        print(f"К изменению: {len(todo)}, уже стоит {target}: {len(users) - len(todo)}\n")
        print(f"{'username':<28}{'id':>6}  {'сейчас':<10}-> станет")
        for u in sorted(todo, key=lambda x: x.username):
            current = "нет (общий)" if u.hwid_device_limit is None else str(u.hwid_device_limit)
            print(f"{u.username:<28}{u.id:>6}  {current:<10}-> {target}")

        if not apply:
            print("\nDRY-RUN: ничего не изменено. Для применения: --apply")
            return

        for u in todo:
            await client.set_device_limit(u.id, target)
            print(f"ok: {u.username} -> {target}")

        print(f"\nГотово: изменено {len(todo)}")
    finally:
        await http.aclose()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Выставить лимит устройств всем в панели")
    parser.add_argument("--apply", action="store_true", help="применить (без флага — dry-run)")
    asyncio.run(main(parser.parse_args().apply))
