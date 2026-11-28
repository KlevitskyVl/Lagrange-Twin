import asyncio
import json
from datetime import datetime
from pathlib import Path

from app.bot.notifier import BotNotifier
from app.core.contracts import AIAgentProtocol
from app.db.repository import Repository
from app.db.session import async_session_factory
from app.ml.summarizer import summarize


def read_transcript(log_path: Path) -> str:
    """Собирает читаемый текст встречи из jsonl-файла RealtimeBot."""
    if not log_path.exists():
        return ""

    lines: list[str] = []
    with log_path.open("r", encoding="utf-8") as f:
        for raw_line in f:
            raw_line = raw_line.strip()
            if not raw_line:
                continue
            try:
                item = json.loads(raw_line)
            except json.JSONDecodeError:
                continue

            text = str(item.get("text", "")).strip()
            if not text:
                continue

            role = "Бот" if item.get("kind") == "bot" else "Участник"
            ts = str(item.get("time", ""))
            try:
                time_part = datetime.fromisoformat(ts).strftime("%H:%M:%S")
            except ValueError:
                time_part = ""

            prefix = f"[{time_part}] {role}" if time_part else role
            lines.append(f"{prefix}: {text}")

    return "\n".join(lines)


async def finalize_meeting_protocol(
    boss_tg_id: int,
    meeting_title: str,
    log_path: Path,
    agent: AIAgentProtocol,
    notifier: BotNotifier,
) -> int | None:
    """
    Читает транскрипт, генерирует саммари через ml.summarizer и протокол через agent,
    сохраняет в БД и отправляет боссу на утверждение.
    """
    transcript = read_transcript(log_path)
    if not transcript:
        return None

    async with async_session_factory() as session:
        repo = Repository(session)
        boss = await repo.get_boss_by_tg(boss_tg_id)
        if not boss:
            return None
        prev = await repo.get_latest_protocol(boss.id)
        recent_edits = await repo.get_recent_edits(boss.id, limit=10)

    draft = await agent.generate_protocol(
        boss=boss,
        meeting_title=meeting_title,
        participants_emails=[],
        transcript=transcript,
        prev_protocol_text=prev.summary_text if prev else None,
        recent_edits=recent_edits,
    )

    summary_text = await asyncio.to_thread(summarize, transcript)
    if summary_text and summary_text.strip():
        draft.summary_text = summary_text.strip()

    if draft.meeting_date.tzinfo is not None:
        draft.meeting_date = draft.meeting_date.replace(tzinfo=None)

    async with async_session_factory() as session:
        repo = Repository(session)
        protocol = await repo.create_protocol(
            boss_id=boss.id,
            draft=draft,
            prev_protocol_id=prev.id if prev else None,
        )

    await notifier.send_protocol_for_approval(boss.id, protocol.id)
    return protocol.id