"""Одноразовый скрипт: записать Telegram ID и заметку (ник и наш ID) всем пользователям панели.

Запуск из каталога backend/:
    python -m scripts.backfill_panel_info            # dry-run: только список, ничего не меняет
    python -m scripts.backfill_panel_info --apply    # применить к пользователям из списка

Берёт из нашей БД всех, у кого есть `remnawave_id`, и сравнивает их `telegramId` и
`description` в панели с тем, что должно быть (та же заметка, что при выдаче доступа).
Совпадающих пропускает, поэтому запуск можно повторять — например, когда у пользователей
появятся ники. Ссылки подписок, ключи и токены не печатаются.
"""

import argparse
import asyncio

from sqlalchemy import select

from app.core.config import settings
from app.db.session import engine, session_factory
from app.integrations.remnawave.client import RemnawaveClient, create_remnawave_http
from app.integrations.remnawave.exceptions import RemnawaveError
from app.models import User
from app.services.subscription import SubscriptionService
from scripts.set_device_limit import fetch_all_users


async def main(apply: bool) -> None:
    """Печатает план изменений и, если указан `--apply`, применяет его.

    Args:
        apply: Применять ли изменения. Без флага скрипт ничего не меняет (dry-run).
    """
    http = create_remnawave_http(settings)
    client = RemnawaveClient(http)

    try:
        async with session_factory() as session:
            users = list(
                (await session.scalars(select(User).where(User.remnawave_id.is_not(None)))).all()
            )

        panel = {u.id: u for u in await fetch_all_users(client)}

        todo = []
        missing = 0
        for user in sorted(users, key=lambda x: x.id):
            rw_user = panel.get(user.remnawave_id)
            if rw_user is None:
                missing += 1
                print(f"нет в панели: user {user.id} (remnawave_id {user.remnawave_id})")
                continue
            description = SubscriptionService._panel_description(user)
            email = SubscriptionService._panel_email(user)
            if (
                rw_user.telegram_id == user.telegram_id
                and rw_user.description == description
                and (email is None or rw_user.email == email)
            ):
                continue
            todo.append((user, rw_user, description, email))

        print(f"Пользователей с привязкой к панели: {len(users)}; нет в панели: {missing}")
        print(f"К изменению: {len(todo)}, уже в порядке: {len(users) - missing - len(todo)}\n")
        print(f"{'user':>6}{'panel id':>10}  {'сейчас':<28}-> станет")
        for user, rw_user, description, _email in todo:
            current = rw_user.description or "—"
            print(f"{user.id:>6}{rw_user.id:>10}  {current:<28}-> {description}")

        if not apply:
            print("\nDRY-RUN: ничего не изменено. Для применения: --apply")
            return

        done = failed = 0
        for user, rw_user, description, email in todo:
            try:
                await client.update_info(rw_user.id, user.telegram_id, description, email=email)
            except RemnawaveError as e:
                failed += 1
                print(f"ОШИБКА: user {user.id}: {e!r}")
                continue
            done += 1
            print(f"ok: user {user.id} -> {description}")

        print(f"\nГотово: изменено {done}, ошибок {failed}")
    finally:
        await http.aclose()
        await engine.dispose()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Записать Telegram ID и заметку всем в панели")
    parser.add_argument("--apply", action="store_true", help="применить (без флага — dry-run)")
    asyncio.run(main(parser.parse_args().apply))
