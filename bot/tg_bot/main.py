import asyncio
from aiogram import Bot, Dispatcher
from bot.tg_bot.config import settings
from bot.tg_bot import handlers


async def main():
    bot = Bot(token=settings.bot_token)
    dp = Dispatcher()

    dp.include_router(handlers.router)
    await dp.start_polling(bot)

if __name__ == '__main__':
    asyncio.run(main())

