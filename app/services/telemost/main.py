import asyncio
from config import SAMPLE_RATE, INPUT_DEVICE, OUTPUT_DEVICE
from audio_io import AudioIO
from realtime import RealtimeBot
from telemost import open_meeting, watch_meeting_exit

# Это надо запускать при конференции
async def start_conference(link: str):
    try:
        browser, page = await open_meeting(link)
        audio = AudioIO(SAMPLE_RATE, INPUT_DEVICE, OUTPUT_DEVICE)
        bot = RealtimeBot(audio)


        bot_task = asyncio.create_task(bot.run())
        exit_task = asyncio.create_task(
            watch_meeting_exit(page)
        )

        done, pending = await asyncio.wait([bot_task, exit_task], return_when=asyncio.FIRST_COMPLETED)

        if bot_task in done:
            await bot_task
    finally:
        if bot_task and not bot_task.done():
            bot_task.cancel()
            await asyncio.gather(
                bot_task,
                return_exceptions=True
            )

        # Останавливаем наблюдение
        if exit_task and not exit_task.done():
            exit_task.cancel()
            await asyncio.gather(
                exit_task,
                return_exceptions=True
            )

        # Закрываем аудио
        if audio:
            audio.close()

        # Закрываем браузер
        if browser:
            await browser.close()

        if playwright:
            await playwright.stop()

        print("Все компоненты остановлены")
    
