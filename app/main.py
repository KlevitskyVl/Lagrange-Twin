import asyncio
import logging

from aiogram import Bot, Dispatcher

from app.bot.handlers import get_root_router
from app.bot.notifier import BotNotifier
from app.core.config import settings
from app.core.contracts import MockAIAgent
from app.db.session import init_db
from app.services.telemost.manager import TelemostManager


logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)


async def main() -> None:
    if not settings.bot_token:
        raise RuntimeError("BOT_TOKEN не задан в .env")

    await init_db()

    bot = Bot(token=settings.bot_token)
    dp = Dispatcher()
    telemost_manager = TelemostManager()

    dp.include_router(get_root_router())
    dp["agent"] = MockAIAgent()
    dp["notifier"] = BotNotifier(bot)
    dp["telemost"] = telemost_manager

    try:
        await dp.start_polling(bot)
    finally:
        await telemost_manager.stop(run_on_finish=False)
        await bot.session.close()


if __name__ == "__main__":
    asyncio.run(main())