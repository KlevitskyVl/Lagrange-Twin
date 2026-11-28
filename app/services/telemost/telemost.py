import asyncio
import os

from playwright.async_api import async_playwright

from .config import BOT_NAME


async def open_meeting(url: str):
    if not url.startswith("https://"):
        raise ValueError("TELEMOST_URL должен начинаться с https://")

    playwright = await async_playwright().start()
    browser = None
    try:
        browser = await playwright.chromium.launch_persistent_context(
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
        return playwright, browser, page
    except Exception:
        if browser:
            await browser.close()
        await playwright.stop()
        raise


async def watch_meeting_exit(page):
    entered_meeting = False

    while not page.is_closed():
        url = page.url.lower()

        if "/j/" in url:
            entered_meeting = True
        elif entered_meeting and "passport.yandex" not in url and "id.yandex" not in url:
            print("Пользователь покинул Телемост")
            return

        await asyncio.sleep(1)

    print("Страница конференции закрыта")