import os
import asyncio
from playwright.async_api import async_playwright
from .config import BOT_NAME

async def open_meeting(url: str):
    if not url.startswith("https://"):
        raise ValueError("TELEMOST_URL должен начинаться с https://")
    async with async_playwright() as p:
        browser = await p.chromium.launch_persistent_context(
            user_data_dir="./browser-profile",
            headless=os.getenv("BROWSER_HEADLESS", "false").lower() == "true",
            args=[
                "--no-sandbox",
                "--autoplay-policy=no-user-gesture-required",
                "--use-fake-ui-for-media-stream",
            ],
            permissions=["microphone"],
        )
        page = browser.pages[0] if browser.pages else await browser.new_page()
        await page.goto(url, wait_until="domcontentloaded")
        print("Открыта страница Телемоста:", url)
        print("Войди в аккаунт при необходимости. Проверь имя и нажми «Подключиться».")
        print("Не закрывай браузер. Для завершения нажми Ctrl+C в терминале.")
    return browser, page


async def watch_meeting_exit(page):
    """
    Возвращает управление, когда страница закрыта
    или пользователь покинул конференцию.
    """

    while not page.is_closed():
        url = page.url.lower()

        # Если Телемост перенаправил пользователя
        # на страницу вне конференции
        if "/j/" not in url:
            print("Пользователь покинул Телемост")
            return

        await asyncio.sleep(1)

    print("Страница конференции закрыта")
        

