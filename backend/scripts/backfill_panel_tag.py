"""Одноразовый скрипт: проставить существующим пользователям метку канала (tag BOT или APP).

Запуск из каталога backend/:
    python -m scripts.backfill_panel_tag            # dry-run: только список, ничего не меняет
    python -m scripts.backfill_panel_tag --apply    # применить к пользователям из списка

Берёт из нашей БД всех, у кого есть `remnawave_id`. Есть Telegram ID — метка BOT, иначе APP.
Пользователей, у которых метка в панели уже есть (в том числе поставленная вручную), не трогает,
поэтому запуск можно повторять. Ссылки подписок, ключи и токены не печатаются.
"""

import argparse
import asyncio
from dataclasses import dataclass, field

from sqlalchemy import select

from app.core.config import settings
from app.db.session import engine, session_factory
from app.integrations.remnawave.client import RemnawaveClient, create_remnawave_http
from app.integrations.remnawave.exceptions import RemnawaveError
from app.integrations.remnawave.schemas import RemnawaveUser
from app.models import User
from app.services.subscription import SubscriptionService
from scripts.set_device_limit import fetch_all_users


@dataclass
class TagPlan:
    """План проставления меток.

    Attributes:
        todo: Тройки (наш пользователь, пользователь панели, метка), которым метку надо поставить.
        missing: Сколько наших пользователей не нашлось в панели.
        already: Сколько уже имеют метку в панели (своя или ручная).
    """

    todo: list[tuple[User, RemnawaveUser, str]] = field(default_factory=list)
    missing: int = 0
    already: int = 0


def plan_tag_updates(users: list[User], panel: dict[int, RemnawaveUser]) -> TagPlan:
    """Решает, кому какую метку поставить.

    Args:
        users: Наши пользователи с привязкой к панели.
        panel: Пользователи панели по их ID.

    Returns:
        План: кому ставим, сколько нет в панели, сколько уже с меткой.
    """
    plan = TagPlan()
    for user in sorted(users, key=lambda x: x.id):
        rw_user = panel.get(user.remnawave_id)
        if rw_user is None:
            plan.missing += 1
            continue
        if rw_user.tag:
            plan.already += 1
            continue
        plan.todo.append((user, rw_user, str(SubscriptionService.panel_tag(user))))
    return plan


async def main(apply: bool) -> None:
    """Печатает план и, если указан `--apply`, применяет его.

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
        plan = plan_tag_updates(users, panel)

        print(f"Пользователей с привязкой к панели: {len(users)}; нет в панели: {plan.missing}")
        print(f"К изменению: {len(plan.todo)}, уже с меткой: {plan.already}\n")
        counts: dict[str, int] = {}
        for user, rw_user, tag in plan.todo:
            counts[tag] = counts.get(tag, 0) + 1
            print(f"user {user.id:>6}  panel {rw_user.id:>6}  -> {tag}")
        print(
            "Итого по меткам: " + (", ".join(f"{k}: {v}" for k, v in sorted(counts.items())) or "—")
        )

        if not apply:
            print("\nDRY-RUN: ничего не изменено. Для применения: --apply")
            return

        done = failed = 0
        for user, rw_user, tag in plan.todo:
            try:
                await client.update_info(rw_user.id, None, None, tag=tag)
            except RemnawaveError as e:
                failed += 1
                print(f"ОШИБКА: user {user.id}: {e!r}")
                continue
            done += 1
            print(f"ok: user {user.id} -> {tag}")

        print(f"\nГотово: изменено {done}, ошибок {failed}")
    finally:
        await http.aclose()
        await engine.dispose()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Проставить метку канала (BOT/APP) в панели")
    parser.add_argument("--apply", action="store_true", help="применить (без флага — dry-run)")
    asyncio.run(main(parser.parse_args().apply))
