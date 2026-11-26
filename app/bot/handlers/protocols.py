from aiogram import F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery

from app.bot.keyboards import ProtocolCb
from app.bot.states import EditStates
from app.core.contracts import AIAgentProtocol, EntityType
from app.db.repository import Repository
from app.db.session import async_session_factory

router = Router()


@router.callback_query(ProtocolCb.filter(F.action == "approve"))
async def cb_protocol_approve(
    callback: CallbackQuery, callback_data: ProtocolCb, agent: AIAgentProtocol
) -> None:
    async with async_session_factory() as session:
        repo = Repository(session)
        protocol = await repo.get_protocol(callback_data.protocol_id)
        if not protocol:
            await callback.answer("Протокол не найден", show_alert=True)
            return

        tasks, meetings = await agent.extract_actions_from_protocol(protocol.summary_text)
        await repo.create_tasks(protocol.boss_id, protocol.id, tasks)
        await repo.approve_protocol(protocol.id)

    tasks_info = "\n".join(
        f"• {t.title} ({t.assignee_email}, до {t.deadline.strftime('%d.%m %H:%M')})"
        for t in tasks
    )
    if callback.message:
        await callback.message.edit_text(
            f"✅ Протокол «{protocol.meeting_title}» утверждён и отправлен в Outlook.\n\n"
            f"Поставлено задач: {len(tasks)}\n{tasks_info}\n"
            f"Назначено встреч: {len(meetings)}"
        )
    await callback.answer("Протокол утверждён")


@router.callback_query(ProtocolCb.filter(F.action == "edit"))
async def cb_protocol_edit(
    callback: CallbackQuery, callback_data: ProtocolCb, state: FSMContext
) -> None:
    await state.set_state(EditStates.waiting_comment)
    await state.update_data(entity_type=EntityType.PROTOCOL.value, entity_id=callback_data.protocol_id)
    if callback.message:
        await callback.message.answer(
            f"Напишите, что изменить в протоколе #{callback_data.protocol_id}:"
        )
    await callback.answer()