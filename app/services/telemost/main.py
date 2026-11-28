import asyncio
import logging
from pathlib import Path

from .audio_io import AudioIO
from .config import INPUT_DEVICE, OUTPUT_DEVICE, SAMPLE_RATE
from .realtime import RealtimeBot
from .telemost import open_meeting, watch_meeting_exit

logger = logging.getLogger(__name__)


async def start_conference(link: str, log_path: Path | None = None) -> None:
    playwright = None
    browser = None
    audio = None
    bot_task: asyncio.Task | None = None
    exit_task: asyncio.Task | None = None

    try:
        result = await open_meeting(link)
        if len(result) == 3:
            playwright, browser, page = result
        else:
            browser, page = result

        audio = AudioIO(SAMPLE_RATE, INPUT_DEVICE, OUTPUT_DEVICE)
        realtime_bot = RealtimeBot(audio, log_path=log_path)

        bot_task = asyncio.create_task(realtime_bot.run(), name="telemost_realtime")
        exit_task = asyncio.create_task(watch_meeting_exit(page), name="telemost_exit")

        done, _ = await asyncio.wait(
            [bot_task, exit_task],
            return_when=asyncio.FIRST_COMPLETED,
        )

        for task in done:
            await task
    finally:
        for task in (bot_task, exit_task):
            if task and not task.done():
                task.cancel()
                await asyncio.gather(task, return_exceptions=True)

        if audio is not None:
            try:
                audio.close()
            except Exception:
                logger.exception("Ошибка при закрытии AudioIO")

        if browser is not None:
            try:
                await browser.close()
            except Exception:
                logger.exception("Ошибка при закрытии браузера")

        if playwright is not None:
            try:
                await playwright.stop()
            except Exception:
                logger.exception("Ошибка при остановке Playwright")

        logger.info("Все компоненты Телемоста остановлены")