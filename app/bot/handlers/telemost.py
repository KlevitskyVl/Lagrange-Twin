from aiogram import Router
from aiogram.filters import Command, CommandObject
from aiogram.types import Message

from app.services.telemost.manager import TelemostManager

router = Router(name="telemost")


@router.message(Command("join"))
async def cmd_join(
    message: Message,
    command: CommandObject,
    telemost: TelemostManager,
) -> None:
    link = (command.args or "").strip()
    if not link or "telemost.yandex." not in link:
        await message.answer(
            "Передайте ссылку на Яндекс Телемост:\n"
            "/join https://telemost.yandex.ru/j/..."
        )
        return

    async def notify_finish(text: str) -> None:
        await message.answer(text)

    try:
        await telemost.start(link, on_finish=notify_finish)
    except RuntimeError as exc:
        await message.answer(str(exc))
        return

    await message.answer(f"Подключаюсь ко встрече:\n{link}")


@router.message(Command("leave"))
async def cmd_leave(message: Message, telemost: TelemostManager) -> None:
    stopped = await telemost.stop()
    if stopped:
        await message.answer("Отключил бота от встречи.")
    else:
        await message.answer("Бот сейчас не участвует во встрече.")


@router.message(Command("call_status"))
async def cmd_call_status(message: Message, telemost: TelemostManager) -> None:
    if telemost.is_running:
        await message.answer(f"Бот сейчас на встрече:\n{telemost.current_link}")
    else:
        await message.answer("Активных встреч нет.")