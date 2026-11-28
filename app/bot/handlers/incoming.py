import asyncio
from io import BytesIO
from typing import Any

from aiogram import F, Router
from aiogram.filters import StateFilter
from aiogram.types import Message

from app.bot.keyboards import agent_confirm_kb
from app.ml.agent import agent
from app.ml.voice import transcribe_voice

router = Router()


def get_thread_config(user_id: int) -> dict[str, Any]:
    return {"configurable": {"thread_id": f"tg_{user_id}", "user_id": user_id}}


def extract_reply_text(result: dict[str, Any]) -> str:
    """Достаёт финальный текст ответа из состояния LangGraph."""
    messages = result.get("messages") or []
    if not messages:
        return "Готово."

    last = messages[-1]
    content = last.content if hasattr(last, "content") else last.get("content", "")

    if isinstance(content, list):
        parts = [
            block.get("text", "") if isinstance(block, dict) else str(block)
            for block in content
        ]
        return "\n".join(p for p in parts if p).strip() or "Готово."

    return str(content).strip() or "Готово."


def format_interrupts(interrupts: list[Any]) -> tuple[str, int]:
    """Форматирует данные из HumanInTheLoopMiddleware для показа пользователю."""
    blocks: list[str] = []
    total_actions = 0

    for item in interrupts:
        val = getattr(item, "value", item)

        if isinstance(val, dict) and "action_requests" in val:
            for req in val["action_requests"]:
                total_actions += 1
                name = req.get("name", "action")
                args = req.get("args", {})

                if name == "send_email":
                    blocks.append(
                        f"📧 Отправка письма\n"
                        f"Кому: {args.get('to', '—')}\n"
                        f"Тема: {args.get('subject', '—')}\n\n"
                        f"{args.get('body', '')}"
                    )
                else:
                    blocks.append(f"Действие: {name}\nПараметры: {args}")
        else:
            total_actions += 1
            blocks.append(str(val))

    text = "⚠️ Требуется подтверждение действия:\n\n" + "\n\n---\n\n".join(blocks)
    return text, max(total_actions, 1)


async def run_agent_and_reply(message: Message, user_text: str) -> None:
    if not message.from_user:
        return

    wait_msg = await message.answer("⏳ Думаю...")
    config = get_thread_config(message.from_user.id)

    try:
        result = await asyncio.to_thread(
            agent.invoke,
            {"messages": [{"role": "user", "content": user_text}]},
            config,
        )
    except Exception as exc:
        await wait_msg.edit_text(f"❌ Ошибка агента: {exc}")
        return

    interrupts = result.get("__interrupt__", [])
    if interrupts:
        confirm_text, count = format_interrupts(interrupts)
        await wait_msg.edit_text(confirm_text, reply_markup=agent_confirm_kb(count))
        return

    reply = extract_reply_text(result)
    await wait_msg.edit_text(reply)


@router.message(StateFilter(None), F.voice)
async def handle_voice(message: Message) -> None:
    if not message.voice or not message.bot:
        return

    buf = BytesIO()
    await message.bot.download(message.voice, destination=buf)
    buf.seek(0)

    try:
        text = await asyncio.to_thread(transcribe_voice, buf)
    except Exception as exc:
        await message.answer(f"❌ Не удалось распознать голосовое: {exc}")
        return

    text = text.strip()
    if not text:
        await message.answer("Не удалось разобрать речь в сообщении.")
        return

    await message.answer(f"🎙 Распознано: {text}")
    await run_agent_and_reply(message, text)


@router.message(StateFilter(None), F.text, ~F.text.startswith("/"))
async def handle_text(message: Message) -> None:
    if not message.text:
        return
    await run_agent_and_reply(message, message.text)