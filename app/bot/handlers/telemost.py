from datetime import datetime
from pathlib import Path

from aiogram import Router
from aiogram.filters import Command, CommandObject
from aiogram.types import Message

from app.bot.notifier import BotNotifier
from app.core.contracts import AIAgentProtocol
from app.db.repository import Repository
from app.db.session import async_session_factory
from app.services.telemost.manager import TelemostManager
from app.services.telemost.protocol_bridge import finalize_meeting_protocol

router = Router(name="telemost")


@router.message(Command("join"))
async def cmd_join(
    message: Message,
    command: CommandObject,
    telemost: TelemostManager,
    agent: AIAgentProtocol,
    notifier: BotNotifier,
) -> None:
    if not message.from_user:
        return

    async with async_session_factory() as session:
        boss = await Repository(session).get_boss_by_tg(message.from_user.id)
    if not boss:
        await message.answer("Сначала настройте профиль руководителя через /setup.")
        return

    raw_args = (command.args or "").strip()
    parts = raw_args.split(maxsplit=1)
    link = parts[0] if parts else ""
    if not link or "telemost.yandex." not in link:
        await message.answer(
            "Передайте ссылку на Яндекс Телемост (название встречи опционально):\n"
            "/join https://telemost.yandex.ru/j/... Синк по продукту"
        )
        return

    meeting_title = (
        parts[1].strip()
        if len(parts) > 1 and parts[1].strip()
        else f"Созвон Телемост {datetime.now():%d.%m %H:%M}"
    )
    boss_tg_id = message.from_user.id

    async def on_finish(
        log_path: Path,
        error_text: str | None,
        manual_stop: bool,
    ) -> None:
        if error_text:
            await message.answer(f"Подключение к встрече прервалось с ошибкой: {error_text}")
        elif not manual_stop:
            await message.answer("Встреча завершена. Формирую протокол...")

        try:
            protocol_id = await finalize_meeting_protocol(
                boss_tg_id=boss_tg_id,
                meeting_title=meeting_title,
                log_path=log_path,
                agent=agent,
                notifier=notifier,
            )
        except Exception as exc:
            await message.answer(f"Не удалось сформировать протокол: {exc}")
            return

        if protocol_id is None:
            await message.answer(
                "Реплик в транскрипте не зафиксировано — протокол не создавался."
            )

    try:
        await telemost.start(link, on_finish=on_finish)
    except RuntimeError as exc:
        await message.answer(str(exc))
        return

    await message.answer(f"Подключаюсь ко встрече «{meeting_title}»:\n{link}")


@router.message(Command("leave"))
async def cmd_leave(message: Message, telemost: TelemostManager) -> None:
    if not message.from_user:
        return

    async with async_session_factory() as session:
        boss = await Repository(session).get_boss_by_tg(message.from_user.id)
    if not boss:
        await message.answer("Сначала настройте профиль руководителя через /setup.")
        return

    if not telemost.is_running:
        await message.answer("Бот сейчас не участвует во встрече.")
        return

    await message.answer("Отключаюсь от встречи и формирую протокол...")
    await telemost.stop(run_on_finish=True)


@router.message(Command("call_status"))
async def cmd_call_status(message: Message, telemost: TelemostManager) -> None:
    if telemost.is_running:
        await message.answer(f"Бот сейчас на встрече:\n{telemost.current_link}")
    else:
        await message.answer("Активных встреч нет.")