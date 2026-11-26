from datetime import datetime, timedelta
from enum import Enum
from typing import Protocol

from pydantic import BaseModel, Field



# 1. Enums


class EmailAction(str, Enum):
    AUTO_APPROVE = "auto_approve"
    ESCALATE_TO_BOSS = "escalate_to_boss"
    IGNORE = "ignore"


class EntityType(str, Enum):
    EMAIL = "email"
    DECISION = "decision"
    PROTOCOL = "protocol"



# 2. Модели данных (DTO)


class BossProfile(BaseModel):
    """Профиль руководителя — настраивается через /setup без кода."""
    id: int
    telegram_id: int
    name: str
    email: str
    tone_of_voice: str = "Деловой, краткий, без воды"
    extra_instructions: str = ""


class MailRule(BaseModel):
    """Правило разбора почты конкретного руководителя."""
    id: int
    boss_id: int
    description: str
    action: EmailAction


class BossEdit(BaseModel):
    """Запись о правке руководителя для персонализации аватара."""
    entity_type: EntityType
    original_text: str
    edited_text: str
    boss_comment: str
    created_at: datetime = Field(default_factory=datetime.now)


class CalendarEvent(BaseModel):
    """Событие из календаря на день."""
    title: str
    start_time: datetime
    end_time: datetime
    participants: list[str] = Field(default_factory=list)
    description: str = ""


class IncomingEmail(BaseModel):
    """Входящее письмо, выгруженное твоим почтовым воркером."""
    message_id: str
    sender_email: str
    sender_name: str
    subject: str
    body: str
    received_at: datetime = Field(default_factory=datetime.now)


class EmailDecision(BaseModel):
    """Вердикт ИИ по входящему письму."""
    action: EmailAction
    priority: int = Field(ge=1, le=3, description="1 — срочно, 2 — обычно, 3 — низкий")
    reason: str
    summary_for_boss: str
    draft_reply: str


class PendingDecision(BaseModel):
    """Карточка решения, которое ждёт именно руководителя."""
    id: int
    source: EntityType
    title: str
    summary: str
    draft_text: str
    created_at: datetime = Field(default_factory=datetime.now)


class TaskItem(BaseModel):
    """Задача, поставленная по итогам утверждённого протокола."""
    title: str
    assignee_name: str
    assignee_email: str
    deadline: datetime


class MeetingItem(BaseModel):
    """Встреча для отправки приглашения (.ics / Outlook)."""
    title: str
    participants_emails: list[str]
    start_time: datetime
    duration_minutes: int = 30
    agenda: str = ""


class ProtocolDraft(BaseModel):
    """Черновик протокола встречи, который уходит руководителю на утверждение."""
    meeting_title: str
    meeting_date: datetime
    participants_emails: list[str]
    summary_text: str
    open_questions: list[str] = Field(default_factory=list)
    tasks: list[TaskItem] = Field(default_factory=list)
    follow_up_meetings: list[MeetingItem] = Field(default_factory=list)



# 3. Контракт ИИ-слоя

class AIAgentProtocol(Protocol):
    async def build_morning_brief(
        self,
        boss: BossProfile,
        events: list[CalendarEvent],
        pending_decisions: list[PendingDecision],
        recent_edits: list[BossEdit],
    ) -> str:
        """Пункт 1: собирает текст утреннего плана дня и блок решений для Telegram."""
        ...

    async def classify_email(
        self,
        boss: BossProfile,
        email: IncomingEmail,
        rules: list[MailRule],
        recent_edits: list[BossEdit],
    ) -> EmailDecision:
        """Пункт 2: решает по правилам — ответить самому или передать руководителю."""
        ...

    async def generate_protocol(
        self,
        boss: BossProfile,
        meeting_title: str,
        participants_emails: list[str],
        transcript: str,
        prev_protocol_text: str | None,
        recent_edits: list[BossEdit],
    ) -> ProtocolDraft:
        """Пункт 4: формирует новый протокол с учётом прошлого протокола и истории правок."""
        ...

    async def apply_boss_edit(
        self,
        boss: BossProfile,
        entity_type: EntityType,
        original_text: str,
        boss_comment: str,
        recent_edits: list[BossEdit],
    ) -> str:
        """Пункт 6: переписывает черновик письма/протокола по правке руководителя."""
        ...

    async def extract_actions_from_protocol(
        self,
        protocol_text: str,
    ) -> tuple[list[TaskItem], list[MeetingItem]]:
        """Пункт 5: извлекает финальные задачи и встречи из утверждённого текста протокола."""
        ...



# 4. Контракт уведомлений в бот


class BotNotifierProtocol(Protocol):
    async def send_protocol_for_approval(self, boss_id: int, protocol_id: int) -> None:
        """Отправляет руководителю в Telegram черновик протокола с кнопками утверждения."""
        ...



# 5. Заглушка для разработки сегодня


class MockAIAgent:
    """Рабочая заглушка: позволяет полностью прогнать бота, БД и почту без LLM."""

    async def build_morning_brief(
        self,
        boss: BossProfile,
        events: list[CalendarEvent],
        pending_decisions: list[PendingDecision],
        recent_edits: list[BossEdit],
    ) -> str:
        lines = [f"Доброе утро, {boss.name}. План на сегодня:\n"]
        if events:
            lines.append("📅 Встречи:")
            for ev in events:
                t_start = ev.start_time.strftime("%H:%M")
                t_end = ev.end_time.strftime("%H:%M")
                lines.append(f"• {t_start}–{t_end} — {ev.title}")
        else:
            lines.append("📅 Встреч на сегодня нет.")

        lines.append(f"\n⚡ Ждут только вашего решения: {len(pending_decisions)} шт.")
        return "\n".join(lines)

    async def classify_email(
        self,
        boss: BossProfile,
        email: IncomingEmail,
        rules: list[MailRule],
        recent_edits: list[BossEdit],
    ) -> EmailDecision:
        text = f"{email.subject} {email.body}".lower()
        escalate_triggers = ("договор", "бюджет", "счёт", "счет", "согласовани", "срочно")
        if any(word in text for word in escalate_triggers):
            return EmailDecision(
                action=EmailAction.ESCALATE_TO_BOSS,
                priority=1,
                reason="Содержит триггер финансового/юридического согласования",
                summary_for_boss=f"От {email.sender_name}: {email.subject}",
                draft_reply=(
                    f"Здравствуйте, {email.sender_name}!\n"
                    f"Ознакомился с запросом по теме «{email.subject}». Согласовано.\n"
                    f"С уважением, {boss.name}"
                ),
            )

        return EmailDecision(
            action=EmailAction.AUTO_APPROVE,
            priority=3,
            reason="Стандартный операционный запрос — подходит под правило автоответа",
            summary_for_boss=f"Автоответ отправлен {email.sender_name} по теме «{email.subject}»",
            draft_reply=(
                f"Здравствуйте, {email.sender_name}!\n"
                f"Принято в работу, спасибо за информацию.\n"
                f"С уважением, {boss.name}"
            ),
        )

    async def generate_protocol(
        self,
        boss: BossProfile,
        meeting_title: str,
        participants_emails: list[str],
        transcript: str,
        prev_protocol_text: str | None,
        recent_edits: list[BossEdit],
    ) -> ProtocolDraft:
        now = datetime.now()
        sample_email = participants_emails[0] if participants_emails else "team@example.com"
        task = TaskItem(
            title="Подготовить обновлённый отчёт по итогам встречи",
            assignee_name="Ответственный сотрудник",
            assignee_email=sample_email,
            deadline=now + timedelta(days=2),
        )
        follow_up = MeetingItem(
            title=f"Синк по задачам: {meeting_title}",
            participants_emails=participants_emails or [sample_email],
            start_time=now + timedelta(days=3),
            duration_minutes=30,
            agenda="Проверка статуса задач из прошлого протокола",
        )
        summary = (
            f"Протокол встречи «{meeting_title}» ({now.strftime('%d.%m.%Y')})\n\n"
            f"Итоги:\n• Зафиксированы основные договорённости (мок).\n"
            f"• Учтено прошлых правок стиля: {len(recent_edits)}.\n\n"
            f"Задачи:\n• {task.title} — {task.assignee_email} (до {task.deadline.strftime('%d.%m')})"
        )
        return ProtocolDraft(
            meeting_title=meeting_title,
            meeting_date=now,
            participants_emails=participants_emails,
            summary_text=summary,
            open_questions=["Уточнить финальный срок релиза у заказчика"],
            tasks=[task],
            follow_up_meetings=[follow_up],
        )

    async def apply_boss_edit(
        self,
        boss: BossProfile,
        entity_type: EntityType,
        original_text: str,
        boss_comment: str,
        recent_edits: list[BossEdit],
    ) -> str:
        return f"{original_text}\n\n[Учтена правка руководителя: {boss_comment}]"

    async def extract_actions_from_protocol(
        self,
        protocol_text: str,
    ) -> tuple[list[TaskItem], list[MeetingItem]]:
        now = datetime.now()
        tasks = [
            TaskItem(
                title="Выполнить договорённости из утверждённого протокола",
                assignee_name="Команда",
                assignee_email="team@example.com",
                deadline=now + timedelta(days=2),
            )
        ]
        meetings = [
            MeetingItem(
                title="Контрольный созвон по протоколу",
                participants_emails=["team@example.com"],
                start_time=now + timedelta(days=3),
                duration_minutes=30,
                agenda="Контроль дедлайнов",
            )
        ]
        return tasks, meetings