"""Эндпоинт проверки работоспособности сервиса."""

from fastapi import APIRouter, Depends, status
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import get_session

router = APIRouter(tags=["/health"], prefix="/health")


@router.get("")
async def health(db: AsyncSession = Depends(get_session)):
    """Проверяет, что приложение живо и база данных отвечает.

    Выполняет `SELECT 1`, чтобы поймать недоступную БД, а не только запущенный
    процесс. Доступность Remnawave здесь не проверяется.

    Returns:
        `{"status": "ok", "db": "ok"}` или ответ 503, если БД недоступна.
    """
    try:
        await db.execute(text("SELECT 1"))
        return {"status": "ok", "db": "ok"}

    except (SQLAlchemyError, OSError):
        return JSONResponse(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            content={"status": "error", "db": "unavailable"},
        )
