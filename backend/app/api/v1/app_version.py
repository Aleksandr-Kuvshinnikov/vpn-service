"""Версия приложения: клиент при запуске узнаёт, вышла ли новая."""

import json
import logging
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import ValidationError

from app.api.deps import log_client_version
from app.core.config import settings
from app.schemas.app import AppVersionRead

logger = logging.getLogger(__name__)

router = APIRouter(tags=["app"], dependencies=[Depends(log_client_version)])


def load_release(path: Path) -> AppVersionRead:
    """Читает файл релиза.

    Файл читается при каждом запросе (он маленький), поэтому выпуск новой версии не требует
    перезапуска backend: достаточно заменить файл.

    Args:
        path: Путь к `app_release.json`.

    Returns:
        Разобранные сведения о релизе.

    Raises:
        FileNotFoundError: Файла нет.
        ValueError: Файл не JSON или поля неверные.
    """
    try:
        return AppVersionRead.model_validate(json.loads(path.read_text(encoding="utf-8")))
    except ValidationError as e:
        raise ValueError(str(e)) from e


@router.get("/app/version", response_model=AppVersionRead)
async def app_version() -> AppVersionRead:
    """Возвращает последнюю версию приложения, минимально поддерживаемую и ссылку на загрузку.

    Публичный: нужен до входа в аккаунт. Если файл релиза недоступен или повреждён, отвечает 503;
    клиент в этом случае просто не показывает обновление.
    """
    try:
        return load_release(Path(settings.app_release_file))
    except (OSError, ValueError):
        logger.exception("app release file is unavailable: %s", settings.app_release_file)
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE, "Release info unavailable"
        ) from None
