import asyncio
import logging

import httpx
from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.client.session.aiohttp import AiohttpSession
from aiogram.client.telegram import TelegramAPIServer
from aiogram.enums import ParseMode
from aiogram.exceptions import TelegramAPIError
from aiogram.types import BotCommand, MenuButtonCommands

from tg_bot import handlers
from tg_bot.backend.client import BackendClient, create_backend_http
from tg_bot.config import settings
from tg_bot.texts import BOT_DESCRIPTION, BOT_NAME, BOT_SHORT_DESCRIPTION, COMMANDS

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)
# httpx пишет в журнал полный адрес запроса, а в адресе heartbeat-монитора есть секретный ключ.
logging.getLogger("httpx").setLevel(logging.WARNING)


async def setup_profile(bot: Bot) -> None:
    """Выставляет профиль бота: название, описания, команды и кнопку меню.

    Перед каждым вызовом сравнивает с текущим значением: setMyName и описания Telegram
    ограничивает по частоте, а бот перезапускается при каждом деплое. Сбой не критичен:
    бот работает и без профиля, ошибка только логируется.
    """
    try:
        if (await bot.get_my_name()).name != BOT_NAME:
            await bot.set_my_name(BOT_NAME)
        if (await bot.get_my_short_description()).short_description != BOT_SHORT_DESCRIPTION:
            await bot.set_my_short_description(BOT_SHORT_DESCRIPTION)
        if (await bot.get_my_description()).description != BOT_DESCRIPTION:
            await bot.set_my_description(BOT_DESCRIPTION)
        commands = [BotCommand(command=name, description=text) for name, text in COMMANDS]
        if await bot.get_my_commands() != commands:
            await bot.set_my_commands(commands)
        await bot.set_chat_menu_button(menu_button=MenuButtonCommands())
    except TelegramAPIError as e:
        logger.warning("setup_profile failed: %s", e)


HEARTBEAT_INTERVAL = 60.0


async def heartbeat(url: str, interval: float = HEARTBEAT_INTERVAL) -> None:
    """Раз в минуту пингует heartbeat-монитор: пока пинги идут, бот и его цикл событий живы.

    Сбой пинга не должен влиять на бота, поэтому ошибка только логируется (один раз подряд,
    чтобы не засорять журнал, пока монитор недоступен).

    Args:
        url: Адрес heartbeat-монитора (GET).
        interval: Пауза между пингами, секунды.
    """
    failed = False
    async with httpx.AsyncClient(timeout=10.0) as client:
        while True:
            try:
                resp = await client.get(url)
                resp.raise_for_status()
                if failed:
                    logger.info("heartbeat restored")
                failed = False
            except httpx.HTTPError as e:
                if not failed:
                    logger.warning("heartbeat failed: %s", type(e).__name__)
                failed = True
            await asyncio.sleep(interval)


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
    await setup_profile(bot)
    ping = None
    if settings.healthcheck_url:
        ping = asyncio.create_task(heartbeat(settings.healthcheck_url))
    try:
        await dp.start_polling(bot)
    finally:
        if ping is not None:
            ping.cancel()
        await http.aclose()


if __name__ == "__main__":
    asyncio.run(main())
