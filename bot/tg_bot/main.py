import asyncio
import logging

from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.client.session.aiohttp import AiohttpSession
from aiogram.client.telegram import TelegramAPIServer
from aiogram.enums import ParseMode
from aiogram.exceptions import TelegramAPIError
from aiogram.types import BotCommand

from tg_bot import handlers
from tg_bot.backend.client import BackendClient, create_backend_http
from tg_bot.config import settings
from tg_bot.texts import COMMANDS

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


async def register_commands(bot: Bot) -> None:
    """Регистрирует команды бота (/start, /menu), чтобы они появились в меню Telegram.

    Сбой не критичен: бот работает и без списка команд, поэтому ошибка только логируется.
    """
    try:
        await bot.set_my_commands(
            [BotCommand(command=name, description=text) for name, text in COMMANDS]
        )
    except TelegramAPIError as e:
        logger.warning("set_my_commands failed: %s", e)


async def main():
    bot = Bot(
        token=settings.bot_token,
        session=AiohttpSession(api=TelegramAPIServer.from_base(settings.telegram_api_url)),
        default=DefaultBotProperties(parse_mode=ParseMode.HTML),
    )
    dp = Dispatcher()

    http = create_backend_http(settings)
    dp["backend"] = BackendClient(http)

    dp.include_router(handlers.router)
    await register_commands(bot)
    try:
        await dp.start_polling(bot)
    finally:
        await http.aclose()


if __name__ == "__main__":
    asyncio.run(main())
