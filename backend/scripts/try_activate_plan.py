"""Ручной сценарий: проверяет `SubscriptionService.activate_plan` на реальной панели.

Запускается вручную: `python -m scripts.try_activate_plan` из каталога backend/.
Создаёт в БД приложения пользователя с telegram_id 999000333 и соответствующего
пользователя `user_{id}` в Remnawave. Ничего не удаляет: тестовые записи нужно
убрать вручную (команда для БД печатается в конце).
"""

import asyncio
from datetime import UTC, datetime

from app.core.config import settings
from app.core.plans import Plan
from app.db.session import engine, session_factory
from app.integrations.remnawave.client import RemnawaveClient, create_remnawave_http
from app.repositories.user import UserRepository
from app.services.subscription import SubscriptionService

TELEGRAM_ID = 999000333


def days_left(expire_at: datetime) -> str:
    """Форматирует остаток до `expire_at` в сутках (целые и точное значение)."""
    delta = expire_at - datetime.now(UTC)
    return f"{delta.days} д (точно {delta.total_seconds() / 86400:.3f} д)"


async def main() -> None:
    """Дважды активирует тариф 1 месяц и печатает срок подписки после каждого шага.

    Ожидание: первый вызов даёт 30 дней тарифа плюс бонус триала (`trial_days`),
    второй продлевает от текущей даты окончания на 30 дней без бонуса.
    """
    engine.echo = False  # приложение включает echo=True; для отчёта SQL не нужен

    http = create_remnawave_http(settings)
    try:
        async with session_factory() as session:
            users = UserRepository(session)
            service = SubscriptionService(session, RemnawaveClient(http), settings)

            if await users.get_by_telegram_id(TELEGRAM_ID) is not None:
                print(f"!!! пользователь telegram_id={TELEGRAM_ID} уже есть в БД — остановка")
                return

            # 1. Тестовый пользователь
            user = await users.create_from_telegram(TELEGRAM_ID)
            await session.commit()
            print(f"user created: id={user.id}, telegram_id={user.telegram_id}")
            print(f"username в Remnawave будет: user_{user.id}")

            # 2. Первая активация: тариф + бонус триала
            rw = await service.activate_plan(user, Plan.M1)
            await session.commit()
            print("\n[1] activate_plan(M1), первый вызов")
            print(f"  remnawave id={rw.id}, status={rw.status}")
            print(f"  expire_at={rw.expire_at}")
            print(f"  осталось: {days_left(rw.expire_at)}")
            print(f"  (ожидаю ~35 = 30 + бонус {settings.trial_days})")
            print(f"  trial_used_at={user.trial_used_at}")
            first_expire = rw.expire_at

            # 3. Повторная активация: продление без бонуса
            rw = await service.activate_plan(user, Plan.M1)
            await session.commit()
            print("\n[2] activate_plan(M1), второй вызов")
            print(f"  expire_at={rw.expire_at}")
            print(f"  осталось: {days_left(rw.expire_at)}  (ожидаю ~65 = 35 + 30)")
            added = (rw.expire_at - first_expire).total_seconds() / 86400
            print(f"  прибавилось к прошлой дате окончания: {added:.3f} д (ожидаю 30)")
            print(f"  trial_used_at={user.trial_used_at}")

            print(f"\nпользователь в Remnawave: user_{user.id} (удалить в панели вручную)")
    finally:
        await http.aclose()
        await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
