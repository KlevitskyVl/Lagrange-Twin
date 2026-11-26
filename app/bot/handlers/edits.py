from aiogram import Router
from aiogram.fsm.context import FSMContext
from aiogram.types import Message

from app.bot.keyboards import decision_kb, protocol_kb
from app.bot.states import EditStates
from app.core.contracts import AIAgentProtocol, EntityType
from app.db.repository import Repository
from app.db.session import async_session_factory

router = Router()


@router.message(EditStates.waiting_comment)
async def handle_edit_comment(
    message: Message, state: FSMContext, agent: AIAgentProtocol
) -> None:
    if not message.from_user:
        return

    comment = (message.text or "").strip()
    data = await state.get_data()
    entity_type = EntityType(data["entity_type"])
    entity_id = int(data["entity_id"])

    async with async_session_factory() as session:
        repo = Repository(session)
        boss = await repo.get_boss_by_tg(message.from_user.id)
        if not boss:
            await state.clear()
            return

        recent_edits = await repo.get_recent_edits(boss.id, limit=10)

        if entity_type == EntityType.DECISION:
            item = await repo.get_decision(entity_id)
            if not item:
                await state.clear()
                return
            updated = await agent.apply_boss_edit(
                boss, entity_type, item.draft_text, comment, recent_edits
            )
            await repo.add_boss_edit(boss.id, entity_type, item.draft_text, updated, comment)
            await repo.update_decision_draft(item.id, updated)
            await state.clear()

            await message.answer(
                f"✏️ Обновлённый черновик (#{item.id}):\n\n{updated}"[:4000],
                reply_markup=decision_kb(item.id),
            )

        elif entity_type == EntityType.PROTOCOL:
            protocol = await repo.get_protocol(entity_id)
            if not protocol:
                await state.clear()
                return
            updated = await agent.apply_boss_edit(
                boss, entity_type, protocol.summary_text, comment, recent_edits
            )
            await repo.add_boss_edit(
                boss.id, entity_type, protocol.summary_text, updated, comment
            )
            await repo.update_protocol_text(protocol.id, updated)
            await state.clear()

            await message.answer(
                f"✏️ Обновлённый протокол (#{protocol.id}):\n\n{updated}"[:4000],
                reply_markup=protocol_kb(protocol.id),
            )