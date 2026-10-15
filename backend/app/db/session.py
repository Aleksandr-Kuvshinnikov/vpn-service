"""Асинхронный движок SQLAlchemy и фабрика сессий."""

from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.core.config import settings

engine = create_async_engine(url=settings.database_url, echo=True, pool_pre_ping=True)


session_factory = async_sessionmaker(engine, expire_on_commit=False)


async def get_session():
    """Отдаёт сессию БД на время одного запроса и закрывает её после.

    Используется как FastAPI-зависимость. Коммит не делается автоматически:
    его вызывают сервисы, когда операция завершена целиком.
    `expire_on_commit=False` позволяет читать атрибуты объектов после коммита
    без повторного обращения к БД.

    Yields:
        Открытая `AsyncSession`.
    """
    async with session_factory() as session:
        yield session
