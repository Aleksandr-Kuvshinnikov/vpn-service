"""Отрисовка экранов: баннеры, кэш file_id, editMessageMedia и запасной путь новым сообщением."""

import os
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from aiogram.exceptions import TelegramBadRequest
from aiogram.types import FSInputFile, Message

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ.setdefault("BOT_TOKEN", "1:test")
os.environ.setdefault("API_URL", "http://backend/api/v1")
os.environ.setdefault("INTERNAL_API_TOKEN", "x")
os.environ.setdefault("SUPPORT_CONTACT", "@support")

from tg_bot import handlers
from tg_bot.banners import BANNER_OF, Banners
from tg_bot.keyboards import back_menu


def photo_message(file_id: str) -> Message:
    return Message.model_construct(photo=[SimpleNamespace(file_id=file_id)])


def test_every_screen_has_a_banner_file():
    banners = Banners()
    for screen in BANNER_OF:
        assert banners.file_for(screen) is not None, screen


def test_file_id_is_cached_after_first_send():
    banners = Banners()
    first = banners.media("menu", "a")
    assert isinstance(first.media, FSInputFile) and first.caption == "a"

    banners.remember("menu", photo_message("FILE123"))
    assert banners.media("menu", "b").media == "FILE123"
    # «Поддержка» использует тот же файл — кэш общий
    assert banners.media("support", "c").media == "FILE123"
    assert isinstance(banners.media("plans", "d").media, FSInputFile)


def test_remember_ignores_non_messages(tmp_path):
    banners = Banners(tmp_path)  # файлов нет
    assert banners.media("menu", "x") is None
    banners.remember("menu", True)


@pytest.fixture
def callback():
    message = SimpleNamespace(
        edit_media=AsyncMock(return_value=photo_message("NEWID")),
        edit_text=AsyncMock(),
        answer_photo=AsyncMock(return_value=photo_message("SENT")),
        answer=AsyncMock(),
    )
    cb = SimpleNamespace(message=message, answer=AsyncMock())
    return cb


async def test_callback_edits_media(callback, monkeypatch):
    monkeypatch.setattr(handlers, "banners", Banners())
    ok = await handlers.render(callback, "menu", "<b>x</b>", back_menu())

    assert ok is True
    callback.message.edit_media.assert_awaited_once()
    media = callback.message.edit_media.await_args.kwargs["media"]
    assert media.caption == "<b>x</b>" and media.parse_mode == "HTML"
    callback.message.answer_photo.assert_not_awaited()
    assert handlers.banners.media("menu", "y").media == "NEWID"


async def test_not_modified_returns_false(callback, monkeypatch):
    monkeypatch.setattr(handlers, "banners", Banners())
    callback.message.edit_media.side_effect = TelegramBadRequest(
        method=None, message="Bad Request: message is not modified"
    )

    assert await handlers.render(callback, "menu", "x", back_menu()) is False
    callback.message.answer_photo.assert_not_awaited()


async def test_old_text_message_gets_a_new_photo_message(callback, monkeypatch):
    monkeypatch.setattr(handlers, "banners", Banners())
    callback.message.edit_media.side_effect = TelegramBadRequest(
        method=None, message="Bad Request: there is no media in the message to edit"
    )

    assert await handlers.render(callback, "key", "x", back_menu()) is True
    callback.message.answer_photo.assert_awaited_once()
    assert handlers.banners.media("key", "y").media == "SENT"


async def test_command_sends_photo(monkeypatch):
    monkeypatch.setattr(handlers, "banners", Banners())
    message = Message.model_construct()
    # Message «заморожен» pydantic'ом: подменяем методы в обход его __setattr__.
    object.__setattr__(message, "answer_photo", AsyncMock(return_value=photo_message("CMD")))
    object.__setattr__(message, "answer", AsyncMock())

    assert await handlers.render(message, "howto", "x", back_menu()) is True
    message.answer_photo.assert_awaited_once()
    message.answer.assert_not_awaited()


async def test_without_banner_files_falls_back_to_text(callback, monkeypatch, tmp_path):
    monkeypatch.setattr(handlers, "banners", Banners(tmp_path))

    await handlers.render(callback, "menu", "x", back_menu())

    callback.message.edit_text.assert_awaited_once()
    callback.message.edit_media.assert_not_awaited()
