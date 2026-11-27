from datetime import datetime, timedelta, timezone
from uuid import uuid4
from zoneinfo import ZoneInfo

from aiogram import Router
from aiogram.filters import Command, CommandObject
from aiogram.filters.callback_data import CallbackData
from aiogram.types import (
    BufferedInputFile,
    CallbackQuery,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    Message,
)
from icalendar import Calendar, Event

from app.core.config import settings
from app.db.repository import Repository
from app.db.session import async_session_factory
from app.services.calendar_ics import _to_ics_utc

router = Router()


class FocusCb(CallbackData, prefix="focus"):
    slot: str


class BriefCb(CallbackData, prefix="brief"):
    task_id: int


def _now_local(tz_name: str | None = None) -> datetime:
    return datetime.now(ZoneInfo(tz_name or settings.timezone))


def _next_workday(hour: int, minute: int = 0, tz_name: str | None = None) -> datetime:
    day = _now_local(tz_name) + timedelta(days=1)
    while day.weekday() >= 5:
        day += timedelta(days=1)
    return day.replace(hour=hour, minute=minute, second=0, microsecond=0)


def _next_monday(hour: int, minute: int = 0, tz_name: str | None = None) -> datetime:
    now = _now_local(tz_name)
    days_ahead = (7 - now.weekday()) % 7 or 7
    day = now + timedelta(days=days_ahead)
    return day.replace(hour=hour, minute=minute, second=0, microsecond=0)


def _build_focus_ics(
    title: str,
    start: datetime,
    duration_minutes: int,
    description: str,
    repeat_weekdays: bool = False,
) -> bytes:
    cal = Calendar()
    cal.add("prodid", "-//Lagrange-Twin//Focus Time//RU")
    cal.add("version", "2.0")
    cal.add("method", "PUBLISH")


    start_utc = _to_ics_utc(start)
    end_utc = start_utc + timedelta(minutes=duration_minutes)

    event = Event()
    event.add("uid", f"{uuid4()}@lagrange-twin")
    event.add("summary", title)
    event.add("dtstart", start_utc)
    event.add("dtend", end_utc)
    event.add("dtstamp", datetime.now(timezone.utc))
    event.add("description", description)
    event.add("status", "CONFIRMED")
    event.add("transp", "OPAQUE")
    event.add("x-microsoft-cdo-busystatus", "BUSY")
    if repeat_weekdays:
        event.add(
            "rrule",
            {"freq": "weekly", "byday": ["MO", "TU", "WE", "TH", "FR"], "count": 5},
        )

    cal.add_component(event)
    return cal.to_ical()


def _focus_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="🎯 Стратегия (ближ. раб. день, 10:00–12:00)",
                    callback_data=FocusCb(slot="strategy").pack(),
                )
            ],
            [
                InlineKeyboardButton(
                    text="🤝 1-on-1 с командой (ближ. раб. день, 15:00–16:00)",
                    callback_data=FocusCb(slot="one_on_one").pack(),
                )
            ],
            [
                InlineKeyboardButton(
                    text="🛡 Защита утра на неделю (Пн–Пт, 09:30–11:00)",
                    callback_data=FocusCb(slot="week_focus").pack(),
                )
            ],
        ]
    )


async def _build_employee_brief(boss_id: int, query: str) -> str:
    async with async_session_factory() as session:
        repo = Repository(session)
        tasks = await repo.get_employee_tasks(boss_id, query)
        protocols = await repo.get_recent_protocols(boss_id, limit=20)

    search_terms = {query.strip().lower()}
    for t in tasks:
        search_terms.add(t.assignee_name.lower())
        search_terms.add(t.assignee_email.lower())

    matched_protocols = []
    for p in protocols:
        haystack = " ".join(p.participants_emails).lower() + " " + p.summary_text.lower()
        if any(term in haystack for term in search_terms):
            matched_protocols.append(p)

    if not tasks and not matched_protocols:
        return f"По запросу «{query}» задач и протоколов пока нет."

    header_name = (
        f"{tasks[0].assignee_name} ({tasks[0].assignee_email})" if tasks else query.strip()
    )
    now = datetime.now()
    open_tasks = [t for t in tasks if t.status == "open"]
    overdue = [t for t in open_tasks if t.deadline < now]
    done_tasks = [t for t in tasks if t.status == "done"]

    lines = [f"👤 Сводка перед встречей: {header_name}\n"]
    lines.append(
        f"Задачи: открытых — {len(open_tasks)} (просрочено: {len(overdue)}), закрытых — {len(done_tasks)}"
    )

    if open_tasks:
        lines.append("\n📌 Актуальные задачи:")
        for t in open_tasks[:8]:
            mark = "🔴" if t.deadline < now else "•"
            lines.append(f"{mark} {t.title} — до {t.deadline.strftime('%d.%m %H:%M')}")

    if matched_protocols:
        lines.append("\n📋 Последние встречи с участием:")
        for p in matched_protocols[:5]:
            lines.append(f"• {p.meeting_date.strftime('%d.%m.%Y')} — {p.meeting_title}")
            if p.open_questions:
                lines.append(f"  Открытый вопрос: {p.open_questions[0]}")

    return "\n".join(lines)[:4000]


@router.message(Command("focus"))
async def cmd_focus(message: Message) -> None:
    if not message.from_user:
        return

    async with async_session_factory() as session:
        boss = await Repository(session).get_boss_by_tg(message.from_user.id)

    if not boss:
        await message.answer("Сначала настрой профиль через /setup.")
        return

    await message.answer(
        "Выбери слот для защиты в календаре — пришлю готовый .ics со статусом «Занят» для Outlook:",
        reply_markup=_focus_kb(),
    )


@router.callback_query(FocusCb.filter())
async def cb_focus_slot(callback: CallbackQuery, callback_data: FocusCb) -> None:
    if callback_data.slot == "strategy":
        start = _next_workday(10, 0)
        ics = _build_focus_ics(
            title="Стратегия и приоритеты (защищённый слот)",
            start=start,
            duration_minutes=120,
            description="Слот защищён ИИ-помощником Lagrange-Twin. Просьба не назначать операционные встречи.",
        )
        filename = "strategy_slot.ics"
        caption = f"🎯 Слот «Стратегия» на {start.strftime('%d.%m %H:%M')} (2 ч). Открой файл, чтобы добавить в Outlook."
    elif callback_data.slot == "one_on_one":
        start = _next_workday(15, 0)
        ics = _build_focus_ics(
            title="Встречи 1-on-1 с командой (защищённый слот)",
            start=start,
            duration_minutes=60,
            description="Время зарезервировано под встречи один на один с сотрудниками.",
        )
        filename = "one_on_one_slot.ics"
        caption = f"🤝 Слот под 1-on-1 на {start.strftime('%d.%m %H:%M')} (1 ч). Открой файл для добавления в Outlook."
    else:
        start = _next_monday(9, 30)
        ics = _build_focus_ics(
            title="Фокус-время руководителя (стратегия)",
            start=start,
            duration_minutes=90,
            description="Ежедневный защищённый блок без совещаний (Пн–Пт).",
            repeat_weekdays=True,
        )
        filename = "weekly_focus.ics"
        caption = (
            f"🛡 Серия фокус-блоков Пн–Пт с {start.strftime('%d.%m')} (09:30–11:00). "
            "Открой файл — Outlook заблокирует все 5 слотов сразу."
        )

    if callback.message:
        await callback.message.answer_document(
            document=BufferedInputFile(ics, filename=filename),
            caption=caption,
        )
    await callback.answer("Файл .ics сформирован")


@router.message(Command("brief"))
async def cmd_brief(message: Message, command: CommandObject) -> None:
    if not message.from_user:
        return

    async with async_session_factory() as session:
        repo = Repository(session)
        boss = await repo.get_boss_by_tg(message.from_user.id)
        if not boss:
            await message.answer("Сначала настрой профиль через /setup.")
            return

        if command.args:
            text = await _build_employee_brief(boss.id, command.args)
            await message.answer(text)
            return

        assignees = await repo.get_boss_assignees(boss.id)

    if not assignees:
        await message.answer(
            "Пока нет задач по сотрудникам. Запусти /demo или напиши: /brief Алексей"
        )
        return

    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text=f"{t.assignee_name} ({t.assignee_email})",
                    callback_data=BriefCb(task_id=t.id).pack(),
                )
            ]
            for t in assignees[:10]
        ]
    )
    await message.answer(
        "Выбери сотрудника для сводки перед встречей (или напиши /brief <имя>):",
        reply_markup=kb,
    )


@router.callback_query(BriefCb.filter())
async def cb_brief_employee(callback: CallbackQuery, callback_data: BriefCb) -> None:
    async with async_session_factory() as session:
        repo = Repository(session)
        boss = await repo.get_boss_by_tg(callback.from_user.id)
        task = await repo.get_task(callback_data.task_id)

    if not boss or not task or task.boss_id != boss.id:
        await callback.answer("Сотрудник не найден", show_alert=True)
        return

    text = await _build_employee_brief(boss.id, task.assignee_email)
    if callback.message:
        await callback.message.answer(text)
    await callback.answer()


@router.message(Command("stats"))
async def cmd_stats(message: Message) -> None:
    if not message.from_user:
        return

    since = datetime.now() - timedelta(days=7)
    async with async_session_factory() as session:
        repo = Repository(session)
        boss = await repo.get_boss_by_tg(message.from_user.id)
        if not boss:
            await message.answer("Сначала настрой профиль через /setup.")
            return
        stats = await repo.get_weekly_stats(boss.id, since)

    auto_emails = max(0, stats["emails_processed"] - stats["decisions_email"])
    if stats["emails_processed"] > 0:
        auto_share = f"{round(auto_emails / stats['emails_processed'] * 100)}%"
    else:
        auto_share = "—"

    freed_minutes = (
        auto_emails * 4
        + stats["decisions_approved"] * 3
        + stats["protocols_approved"] * 25
        + stats["tasks_total"] * 2
    )
    freed_hours = freed_minutes / 60

    text = (
        f"📊 Недельная сводка Lagrange-Twin ({since.strftime('%d.%m')}–{datetime.now().strftime('%d.%m')})\n\n"
        f"⏱ Освобождено времени: ~{freed_hours:.1f} ч ({freed_minutes} мин)\n\n"
        f"📩 Почта:\n"
        f"• Обработано писем: {stats['emails_processed']}\n"
        f"• Закрыто без участия руководителя: {auto_emails} ({auto_share})\n"
        f"• Решений утверждено в боте: {stats['decisions_approved']} из {stats['decisions_total']}\n\n"
        f"📋 Встречи и задачи:\n"
        f"• Утверждено протоколов: {stats['protocols_approved']} из {stats['protocols_total']}\n"
        f"• Поставлено задач за неделю: {stats['tasks_total']} (сейчас открыто: {stats['tasks_open']})\n\n"
        f"🧠 Обучение на правках:\n"
        f"• Учтено правок руководителя: {stats['edits_count']}"
    )
    await message.answer(text)