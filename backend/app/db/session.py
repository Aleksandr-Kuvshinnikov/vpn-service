from app.core.config import settings
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker




engine = create_async_engine(url=settings.database_url, echo=True, pool_pre_ping=True)




session_factory = async_sessionmaker(engine, expire_on_commit=False)


async def get_session():
    async with session_factory()  as session:
        yield session



