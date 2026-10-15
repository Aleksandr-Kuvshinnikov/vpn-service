"""Точка входа: создание приложения FastAPI, роутеров и жизненного цикла ресурсов."""

from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.api.errors import register_exceptions_handlers
from app.api.v1.router import api_router
from app.core.config import settings
from app.db.session import engine
from app.integrations.remnawave.client import create_remnawave_http


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Управляет общими ресурсами на время работы приложения.

    При старте создаётся один HTTP-клиент Remnawave (с переиспользованием
    соединений) и кладётся в `app.state`. При остановке клиент закрывается,
    а пул соединений БД освобождается.

    Args:
        app: Приложение, в `state` которого кладётся клиент.
    """
    app.state.remnawave_http = create_remnawave_http(settings)
    yield
    await app.state.remnawave_http.aclose()
    await engine.dispose()


app = FastAPI(title="VPN Service", lifespan=lifespan)

app.include_router(api_router, prefix="/api/v1")

register_exceptions_handlers(app)
