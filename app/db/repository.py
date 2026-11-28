from datetime import datetime

from sqlalchemy import delete, desc, func, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.contracts import (
    BossEdit,
    BossProfile,
    EmailAction,
    EntityType,
    MailRule,
    PendingDecision,
    ProtocolDraft,
    TaskItem,
)
from app.db.models import (
    BossEditModel,
    BossModel,
    DecisionModel,
    MailRuleModel,
    ProcessedEmailModel,
    ProtocolModel,
    TaskModel,
)


class Repository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    # Руководители (/setup и масштабирование)

    @staticmethod
    def _to_boss_dto(row: BossModel) -> BossProfile:
        return BossProfile(
            id=row.id,
            telegram_id=row.telegram_id,
            name=row.name,
            email=row.email,
            mail_password=row.mail_password or "",
            tone_of_voice=row.tone_of_voice,
            extra_instructions=row.extra_instructions,
        )

    async def upsert_boss(
        self,
        telegram_id: int,
        name: str,
        email: str,
        tone_of_voice: str,
        extra_instructions: str = "",
        mail_password: str | None = None,
    ) -> BossProfile:
        res = await self.session.execute(
            select(BossModel).where(BossModel.telegram_id == telegram_id)
        )
        boss = res.scalar_one_or_none()
        if boss is None:
            boss = BossModel(
                telegram_id=telegram_id,
                name=name,
                email=email,
                mail_password=mail_password or "",
                tone_of_voice=tone_of_voice,
                extra_instructions=extra_instructions,
            )
            self.session.add(boss)
        else:
            boss.name = name
            boss.email = email
            boss.tone_of_voice = tone_of_voice
            boss.extra_instructions = extra_instructions
            if mail_password is not None:
                boss.mail_password = mail_password

        await self.session.commit()
        await self.session.refresh(boss)
        return self._to_boss_dto(boss)

    async def get_boss_by_tg(self, telegram_id: int) -> BossProfile | None:
        res = await self.session.execute(
            select(BossModel).where(BossModel.telegram_id == telegram_id)
        )
        row = res.scalar_one_or_none()
        return self._to_boss_dto(row) if row else None

    async def get_boss_by_id(self, boss_id: int) -> BossProfile | None:
        row = await self.session.get(BossModel, boss_id)
        return self._to_boss_dto(row) if row else None

    async def list_bosses(self) -> list[BossProfile]:
        res = await self.session.execute(select(BossModel))
        return [self._to_boss_dto(r) for r in res.scalars().all()]

    # Правила почты

    async def add_mail_rule(
        self, boss_id: int, description: str, action: EmailAction
    ) -> MailRule:
        rule = MailRuleModel(boss_id=boss_id, description=description, action=action.value)
        self.session.add(rule)
        await self.session.commit()
        await self.session.refresh(rule)
        return MailRule(
            id=rule.id,
            boss_id=rule.boss_id,
            description=rule.description,
            action=EmailAction(rule.action),
        )

    async def get_mail_rules(self, boss_id: int) -> list[MailRule]:
        res = await self.session.execute(
            select(MailRuleModel).where(MailRuleModel.boss_id == boss_id)
        )
        return [
            MailRule(
                id=r.id,
                boss_id=r.boss_id,
                description=r.description,
                action=EmailAction(r.action),
            )
            for r in res.scalars().all()
        ]

    # Очередь решений

    async def create_decision(
        self,
        boss_id: int,
        source: EntityType,
        title: str,
        summary: str,
        draft_text: str,
        reply_to_email: str | None = None,
    ) -> DecisionModel:
        item = DecisionModel(
            boss_id=boss_id,
            source=source.value,
            title=title,
            summary=summary,
            draft_text=draft_text,
            reply_to_email=reply_to_email,
            status="pending",
        )
        self.session.add(item)
        await self.session.commit()
        await self.session.refresh(item)
        return item

    async def get_decision(self, decision_id: int) -> DecisionModel | None:
        return await self.session.get(DecisionModel, decision_id)

    async def get_pending_decisions(self, boss_id: int) -> list[PendingDecision]:
        res = await self.session.execute(
            select(DecisionModel)
            .where(DecisionModel.boss_id == boss_id, DecisionModel.status == "pending")
            .order_by(DecisionModel.created_at)
        )
        return [
            PendingDecision(
                id=r.id,
                source=EntityType(r.source),
                title=r.title,
                summary=r.summary,
                draft_text=r.draft_text,
                created_at=r.created_at,
            )
            for r in res.scalars().all()
        ]

    async def update_decision_draft(self, decision_id: int, new_draft: str) -> None:
        await self.session.execute(
            update(DecisionModel)
            .where(DecisionModel.id == decision_id)
            .values(draft_text=new_draft)
        )
        await self.session.commit()

    async def set_decision_status(self, decision_id: int, status: str) -> None:
        await self.session.execute(
            update(DecisionModel)
            .where(DecisionModel.id == decision_id)
            .values(status=status)
        )
        await self.session.commit()

    # Протоколы

    async def create_protocol(
        self,
        boss_id: int,
        draft: ProtocolDraft,
        prev_protocol_id: int | None = None,
    ) -> ProtocolModel:
        item = ProtocolModel(
            boss_id=boss_id,
            meeting_title=draft.meeting_title,
            meeting_date=draft.meeting_date,
            participants_emails=draft.participants_emails,
            summary_text=draft.summary_text,
            open_questions=draft.open_questions,
            status="draft",
            prev_protocol_id=prev_protocol_id,
        )
        self.session.add(item)
        await self.session.commit()
        await self.session.refresh(item)
        return item

    async def get_protocol(self, protocol_id: int) -> ProtocolModel | None:
        return await self.session.get(ProtocolModel, protocol_id)

    async def get_latest_protocol(self, boss_id: int) -> ProtocolModel | None:
        res = await self.session.execute(
            select(ProtocolModel)
            .where(ProtocolModel.boss_id == boss_id)
            .order_by(desc(ProtocolModel.created_at))
            .limit(1)
        )
        return res.scalar_one_or_none()

    async def update_protocol_text(self, protocol_id: int, new_text: str) -> None:
        await self.session.execute(
            update(ProtocolModel)
            .where(ProtocolModel.id == protocol_id)
            .values(summary_text=new_text)
        )
        await self.session.commit()

    async def approve_protocol(self, protocol_id: int) -> None:
        await self.session.execute(
            update(ProtocolModel)
            .where(ProtocolModel.id == protocol_id)
            .values(status="approved")
        )
        await self.session.commit()

    # Задачи и контроль сроков

    async def create_tasks(
        self, boss_id: int, protocol_id: int, tasks: list[TaskItem]
    ) -> list[TaskModel]:
        rows = [
            TaskModel(
                boss_id=boss_id,
                protocol_id=protocol_id,
                title=t.title,
                assignee_name=t.assignee_name,
                assignee_email=t.assignee_email,
                deadline=t.deadline,
                status="open",
            )
            for t in tasks
        ]
        self.session.add_all(rows)
        await self.session.commit()
        return rows

    async def get_due_tasks(self, before_dt: datetime) -> list[TaskModel]:
        res = await self.session.execute(
            select(TaskModel).where(
                TaskModel.status == "open",
                TaskModel.reminded.is_(False),
                TaskModel.deadline <= before_dt,
            )
        )
        return list(res.scalars().all())

    async def mark_task_reminded(self, task_id: int) -> None:
        await self.session.execute(
            update(TaskModel).where(TaskModel.id == task_id).values(reminded=True)
        )
        await self.session.commit()

    # Память правок руководителя

    async def add_boss_edit(
        self,
        boss_id: int,
        entity_type: EntityType,
        original_text: str,
        edited_text: str,
        boss_comment: str,
    ) -> BossEdit:
        row = BossEditModel(
            boss_id=boss_id,
            entity_type=entity_type.value,
            original_text=original_text,
            edited_text=edited_text,
            boss_comment=boss_comment,
        )
        self.session.add(row)
        await self.session.commit()
        await self.session.refresh(row)
        return BossEdit(
            entity_type=EntityType(row.entity_type),
            original_text=row.original_text,
            edited_text=row.edited_text,
            boss_comment=row.boss_comment,
            created_at=row.created_at,
        )

    async def get_recent_edits(self, boss_id: int, limit: int = 10) -> list[BossEdit]:
        res = await self.session.execute(
            select(BossEditModel)
            .where(BossEditModel.boss_id == boss_id)
            .order_by(desc(BossEditModel.created_at))
            .limit(limit)
        )
        return [
            BossEdit(
                entity_type=EntityType(r.entity_type),
                original_text=r.original_text,
                edited_text=r.edited_text,
                boss_comment=r.boss_comment,
                created_at=r.created_at,
            )
            for r in res.scalars().all()
        ]

    # Дедупликация входящих писем

    async def is_email_processed(self, boss_id: int, message_id: str) -> bool:
        res = await self.session.execute(
            select(ProcessedEmailModel.id).where(
                ProcessedEmailModel.boss_id == boss_id,
                ProcessedEmailModel.message_id == message_id,
            )
        )
        return res.scalar_one_or_none() is not None

    async def mark_email_processed(self, boss_id: int, message_id: str) -> None:
        self.session.add(ProcessedEmailModel(boss_id=boss_id, message_id=message_id))
        await self.session.commit()

    async def get_weekly_stats(self, boss_id: int, since: datetime) -> dict[str, int]:
        async def _count(stmt) -> int:
            res = await self.session.execute(stmt)
            return int(res.scalar_one())

        return {
            "emails_processed": await _count(
                select(func.count(ProcessedEmailModel.id)).where(
                    ProcessedEmailModel.boss_id == boss_id,
                    ProcessedEmailModel.processed_at >= since,
                )
            ),
            "decisions_total": await _count(
                select(func.count(DecisionModel.id)).where(
                    DecisionModel.boss_id == boss_id,
                    DecisionModel.created_at >= since,
                )
            ),
            "decisions_email": await _count(
                select(func.count(DecisionModel.id)).where(
                    DecisionModel.boss_id == boss_id,
                    DecisionModel.source == EntityType.EMAIL.value,
                    DecisionModel.created_at >= since,
                )
            ),
            "decisions_approved": await _count(
                select(func.count(DecisionModel.id)).where(
                    DecisionModel.boss_id == boss_id,
                    DecisionModel.status == "approved",
                    DecisionModel.created_at >= since,
                )
            ),
            "protocols_total": await _count(
                select(func.count(ProtocolModel.id)).where(
                    ProtocolModel.boss_id == boss_id,
                    ProtocolModel.created_at >= since,
                )
            ),
            "protocols_approved": await _count(
                select(func.count(ProtocolModel.id)).where(
                    ProtocolModel.boss_id == boss_id,
                    ProtocolModel.status == "approved",
                    ProtocolModel.created_at >= since,
                )
            ),
            "tasks_total": await _count(
                select(func.count(TaskModel.id)).where(
                    TaskModel.boss_id == boss_id,
                    TaskModel.created_at >= since,
                )
            ),
            "tasks_open": await _count(
                select(func.count(TaskModel.id)).where(
                    TaskModel.boss_id == boss_id,
                    TaskModel.status == "open",
                )
            ),
            "edits_count": await _count(
                select(func.count(BossEditModel.id)).where(
                    BossEditModel.boss_id == boss_id,
                    BossEditModel.created_at >= since,
                )
            ),
        }

    async def get_task(self, task_id: int) -> TaskModel | None:
        return await self.session.get(TaskModel, task_id)

    async def get_employee_tasks(self, boss_id: int, query: str) -> list[TaskModel]:
        pattern = f"%{query.strip()}%"
        res = await self.session.execute(
            select(TaskModel)
            .where(
                TaskModel.boss_id == boss_id,
                or_(
                    TaskModel.assignee_name.ilike(pattern),
                    TaskModel.assignee_email.ilike(pattern),
                ),
            )
            .order_by(TaskModel.deadline)
        )
        return list(res.scalars().all())

    async def get_boss_assignees(self, boss_id: int) -> list[TaskModel]:
        res = await self.session.execute(
            select(TaskModel)
            .where(TaskModel.boss_id == boss_id)
            .order_by(desc(TaskModel.created_at))
        )
        seen: set[str] = set()
        unique: list[TaskModel] = []
        for task in res.scalars().all():
            key = task.assignee_email.lower()
            if key not in seen:
                seen.add(key)
                unique.append(task)
        return unique

    async def get_recent_protocols(self, boss_id: int, limit: int = 20) -> list[ProtocolModel]:
        res = await self.session.execute(
            select(ProtocolModel)
            .where(ProtocolModel.boss_id == boss_id)
            .order_by(desc(ProtocolModel.meeting_date))
            .limit(limit)
        )
        return list(res.scalars().all())

    async def clear_mail_rules(self, boss_id: int, action: EmailAction) -> None:
        await self.session.execute(
            delete(MailRuleModel).where(
                MailRuleModel.boss_id == boss_id,
                MailRuleModel.action == action.value,
            )
        )
        await self.session.commit()