from aiogram import Bot

from app.bot.keyboards import protocol_kb
from app.db.repository import Repository
from app.db.session import async_session_factory


class BotNotifier:
    def __init__(self, bot: Bot) -> None:
        self.bot = bot

    async def send_protocol_for_approval(self, boss_id: int, protocol_id: int) -> None:
        async with async_session_factory() as session:
            repo = Repository(session)
            boss = await repo.get_boss_by_id(boss_id)
            protocol = await repo.get_protocol(protocol_id)

        if not boss or not protocol:
            return

        questions = ""
        if protocol.open_questions:
            items = "\n".join(f"• {q}" for q in protocol.open_questions)
            questions = f"\n\nОткрытые вопросы:\n{items}"

        text = f"📋 Протокол на утверждение\n\n{protocol.summary_text}{questions}"
        await self.bot.send_message(
            chat_id=boss.telegram_id,
            text=text[:4000],
            reply_markup=protocol_kb(protocol.id),
        )