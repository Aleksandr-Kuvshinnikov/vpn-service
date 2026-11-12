"""Баннеры экранов: картинка над текстом и кэш `file_id`.

Первый раз баннер загружается файлом (`FSInputFile`); Telegram возвращает `file_id`, и
дальше тот же экран отправляется по нему без загрузки. Кэш в памяти процесса: после
перезапуска каждый баннер загрузится заново один раз. Ключ кэша — SHA-256 файла, поэтому
перегенерированный баннер (`tools/make_banners.py`) не попадёт под старый `file_id`.
"""

import hashlib
import logging
from pathlib import Path

from aiogram.types import FSInputFile, InputMediaPhoto, Message

logger = logging.getLogger(__name__)

ASSETS_DIR = Path(__file__).resolve().parents[1] / "assets" / "banners"

# Экран → файл баннера. Экраны без своего баннера берут ближайший по смыслу.
BANNER_OF = {
    "start": "menu",
    "menu": "menu",
    "support": "menu",
    "docs": "menu",
    "error": "menu",
    "stats": "menu",
    "plans": "plans",
    "method": "plans",
    "pay": "plans",
    "subscription": "subscription",
    "nosub": "subscription",
    "devices": "subscription",
    "key": "key",
    "howto": "howto",
    "trial": "trial",
    "bonus": "bonus",
    "paid": "paid",
}


class Banners:
    """Хранилище баннеров с кэшем `file_id`."""

    def __init__(self, directory: Path = ASSETS_DIR) -> None:
        self.directory = directory
        self._digests: dict[str, str] = {}
        self._file_ids: dict[str, str] = {}
        for name in set(BANNER_OF.values()):
            path = directory / f"{name}.png"
            if path.is_file():
                self._digests[name] = hashlib.sha256(path.read_bytes()).hexdigest()
        missing = sorted(set(BANNER_OF.values()) - set(self._digests))
        if missing:
            logger.warning("Banners missing in %s: %s", directory, ", ".join(missing))

    def file_for(self, screen: str) -> str | None:
        """Имя файла баннера для экрана или None, если файла нет."""
        name = BANNER_OF.get(screen, "menu")
        return name if name in self._digests else None

    def media(self, screen: str, caption: str) -> InputMediaPhoto | None:
        """Медиа для `edit_media` / `answer_photo`: по `file_id`, если он уже известен."""
        name = self.file_for(screen)
        if name is None:
            return None
        file_id = self._file_ids.get(self._digests[name])
        source = file_id if file_id else FSInputFile(self.directory / f"{name}.png")
        return InputMediaPhoto(media=source, caption=caption, parse_mode="HTML")

    def remember(self, screen: str, sent: object) -> None:
        """Запоминает `file_id` из отправленного сообщения (ответ sendPhoto / editMessageMedia)."""
        name = self.file_for(screen)
        if name is None or not isinstance(sent, Message) or not sent.photo:
            return
        self._file_ids[self._digests[name]] = sent.photo[-1].file_id
