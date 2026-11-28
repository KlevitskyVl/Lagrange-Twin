import asyncio

from aiogram import Router
from aiogram.types import CallbackQuery
from langgraph.types import Command

from app.bot.handlers.incoming import (
    extract_reply_text,
    format_interrupts,
    get_thread_config,
)
from app.bot.keyboards import AgentActionCb, agent_confirm_kb
from app.ml.agent import agent

router = Router()


@router.callback_query(AgentActionCb.filter())
async def cb_agent_action(
    callback: CallbackQuery, callback_data: AgentActionCb
) -> None:
    await callback.answer()
    if not callback.message:
        return

    config = get_thread_config(callback.from_user.id)

    if callback_data.action == "approve":
        decision = {"type": "approve"}
        status_text = "⏳ Выполняю подтверждённое действие..."
    else:
        decision = {
            "type": "reject",
            "message": "Пользователь отклонил отправку письма.",
        }
        status_text = "⏳ Отменяю действие..."

    decisions = [decision for _ in range(callback_data.count)]
    await callback.message.edit_text(status_text)

    try:
        result = await asyncio.to_thread(
            agent.invoke,
            Command(resume={"decisions": decisions}),
            config,
        )
    except Exception as exc:
        await callback.message.edit_text(f"❌ Ошибка при продолжении: {exc}")
        return

    interrupts = result.get("__interrupt__", [])
    if interrupts:
        confirm_text, count = format_interrupts(interrupts)
        await callback.message.edit_text(
            confirm_text, reply_markup=agent_confirm_kb(count)
        )
        return

    reply = extract_reply_text(result)
    prefix = "✅ Подтверждено.\n\n" if callback_data.action == "approve" else "🚫 Отклонено.\n\n"
    await callback.message.edit_text(f"{prefix}{reply}")