from datetime import datetime, timedelta

from aiogram import Bot, F, Router
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message

from app.bot.keyboards import DecisionCb, decision_kb
from app.bot.notifier import BotNotifier
from app.bot.states import EditStates
from app.core.contracts import (
    AIAgentProtocol,
    BossProfile,
    CalendarEvent,
    EntityType,
    ProtocolDraft,
    TaskItem,
)
from app.db.repository import Repository
from app.db.session import async_session_factory

router = Router()


async def send_morning_digest(bot: Bot, boss: BossProfile, agent: AIAgentProtocol) -> None:
    async with async_session_factory() as session:
        repo = Repository(session)
        pending = await repo.get_pending_decisions(boss.id)
        recent_edits = await repo.get_recent_edits(boss.id, limit=5)

    now = datetime.now()
    sample_events = [
        CalendarEvent(
            title="Еженедельный синк с командой разработки",
            start_time=now.replace(hour=11, minute=0, second=0, microsecond=0),
            end_time=now.replace(hour=11, minute=45, second=0, microsecond=0),
        ),
        CalendarEvent(
            title="Согласование бюджета Q4",
            start_time=now.replace(hour=15, minute=0, second=0, microsecond=0),
            end_time=now.replace(hour=15, minute=30, second=0, microsecond=0),
        ),
    ]

    brief = await agent.build_morning_brief(boss, sample_events, pending, recent_edits)
    await bot.send_message(chat_id=boss.telegram_id, text=brief)

    for item in pending:
        card = (
            f"⚡ Решение #{item.id}: {item.title}\n"
            f"Суть: {item.summary}\n\n"
            f"Черновик ответа:\n{item.draft_text}"
        )
        await bot.send_message(
            chat_id=boss.telegram_id,
            text=card[:4000],
            reply_markup=decision_kb(item.id),
        )


@router.message(Command("morning"))
async def cmd_morning(message: Message, bot: Bot, agent: AIAgentProtocol) -> None:
    if not message.from_user:
        return

    async with async_session_factory() as session:
        boss = await Repository(session).get_boss_by_tg(message.from_user.id)

    if not boss:
        await message.answer("Сначала настрой профиль через /setup.")
        return

    await send_morning_digest(bot, boss, agent)


@router.message(Command("demo"))
async def cmd_demo(message: Message, bot: Bot) -> None:
    if not message.from_user:
        return

    async with async_session_factory() as session:
        repo = Repository(session)
        boss = await repo.get_boss_by_tg(message.from_user.id)
        if not boss:
            await message.answer("Сначала настрой профиль через /setup.")
            return

        await repo.create_decision(
            boss_id=boss.id,
            source=EntityType.EMAIL,
            title="Согласование счёта на облачную инфраструктуру (120 000 ₽)",
            summary="Письмо от финансового отдела: требуется подтверждение оплаты до 18:00.",
            draft_text=f"Добрый день! Счёт согласован, передаю в оплату.\nС уважением, {boss.name}",
            reply_to_email="finance@example.com",
        )

        draft = ProtocolDraft(
            meeting_title="Планерка по запуску пилота",
            meeting_date=datetime.now(),
            participants_emails=[boss.email, "lead@example.com"],
            summary_text=(
                "Итоги встречи «Планерка по запуску пилота»:\n"
                "• Утвердили дедлайн релиза на пятницу.\n"
                "• Нагрузочное тестирование перенесли на четверг."
            ),
            open_questions=["Кто подписывает акт приёмки со стороны заказчика?"],
            tasks=[
                TaskItem(
                    title="Провести нагрузочное тестирование",
                    assignee_name="Алексей",
                    assignee_email="lead@example.com",
                    deadline=datetime.now() + timedelta(days=1),
                )
            ],
        )
        protocol = await repo.create_protocol(boss.id, draft)

    await message.answer("Тестовые данные созданы. Запускаю /morning и присылаю протокол...")
    await BotNotifier(bot).send_protocol_for_approval(boss.id, protocol.id)


@router.callback_query(DecisionCb.filter(F.action == "approve"))
async def cb_decision_approve(callback: CallbackQuery, callback_data: DecisionCb) -> None:
    async with async_session_factory() as session:
        repo = Repository(session)
        boss = await repo.get_boss_by_tg(callback.from_user.id)
        item = await repo.get_decision(callback_data.decision_id)
        if not boss or not item or item.boss_id != boss.id:
            await callback.answer("Карточка не найдена", show_alert=True)
            return
        await repo.set_decision_status(item.id, "approved")

    if callback.message:
        await callback.message.edit_text(
            f"✅ Утверждено: {item.title}\n\nОтправленный текст:\n{item.draft_text}"
        )
    await callback.answer("Утверждено")


@router.callback_query(DecisionCb.filter(F.action == "reject"))
async def cb_decision_reject(callback: CallbackQuery, callback_data: DecisionCb) -> None:
    async with async_session_factory() as session:
        repo = Repository(session)
        boss = await repo.get_boss_by_tg(callback.from_user.id)
        item = await repo.get_decision(callback_data.decision_id)
        if not boss or not item or item.boss_id != boss.id:
            await callback.answer("Карточка не найдена", show_alert=True)
            return
        await repo.set_decision_status(item.id, "rejected")

    if callback.message:
        await callback.message.edit_text(f"❌ Отклонено: {item.title}")
    await callback.answer("Отклонено")


@router.callback_query(DecisionCb.filter(F.action == "edit"))
async def cb_decision_edit(
    callback: CallbackQuery, callback_data: DecisionCb, state: FSMContext
) -> None:
    async with async_session_factory() as session:
        repo = Repository(session)
        boss = await repo.get_boss_by_tg(callback.from_user.id)
        item = await repo.get_decision(callback_data.decision_id)
        if not boss or not item or item.boss_id != boss.id:
            await callback.answer("Карточка не найдена", show_alert=True)
            return

    await state.set_state(EditStates.waiting_comment)
    await state.update_data(entity_type=EntityType.DECISION.value, entity_id=item.id)
    if callback.message:
        await callback.message.answer(
            f"Напишите, что поправить в решении #{item.id}:"
        )
    await callback.answer()