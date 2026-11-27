import logging
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from aiogram import Bot
from apscheduler.schedulers.asyncio import AsyncIOScheduler

from app.bot.handlers.morning import send_morning_digest
from app.bot.keyboards import decision_kb
from app.core.config import settings
from app.core.contracts import AIAgentProtocol, EmailAction, EntityType
from app.db.repository import Repository
from app.db.session import async_session_factory
from app.services.mail_client import MailClient

logger = logging.getLogger(__name__)


async def run_morning_digests(bot: Bot, agent: AIAgentProtocol) -> None:
    async with async_session_factory() as session:
        bosses = await Repository(session).list_bosses()

    for boss in bosses:
        await send_morning_digest(bot, boss, agent)


async def check_incoming_emails(
    bot: Bot, agent: AIAgentProtocol, mail_client: MailClient
) -> None:
    if not mail_client.is_imap_configured:
        return

    incoming = await mail_client.fetch_unread()
    if not incoming:
        return

    async with async_session_factory() as session:
        repo = Repository(session)
        bosses = await repo.list_bosses()

        for boss in bosses:
            rules = await repo.get_mail_rules(boss.id)
            recent_edits = await repo.get_recent_edits(boss.id, limit=5)

            for mail in incoming:
                if await repo.is_email_processed(boss.id, mail.message_id):
                    continue

                decision = await agent.classify_email(boss, mail, rules, recent_edits)

                if decision.action == EmailAction.AUTO_APPROVE:
                    sent = await mail_client.send_email(
                        to_emails=[mail.sender_email],
                        subject=f"Re: {mail.subject}",
                        body=decision.draft_reply,
                    )
                    if not sent:
                        logger.warning(
                            "Автоответ для %s не отправлен, письмо оставлено необработанным",
                            mail.sender_email,
                        )
                        continue
                    logger.info("Автоответ для %s по теме %s", mail.sender_email, mail.subject)

                elif decision.action == EmailAction.ESCALATE_TO_BOSS:
                    item = await repo.create_decision(
                        boss_id=boss.id,
                        source=EntityType.EMAIL,
                        title=mail.subject,
                        summary=decision.summary_for_boss,
                        draft_text=decision.draft_reply,
                        reply_to_email=mail.sender_email,
                    )
                    card = (
                        f"📩 Новое письмо требует решения (#{item.id})\n"
                        f"От: {mail.sender_name} ({mail.sender_email})\n"
                        f"Тема: {item.title}\n"
                        f"Суть: {item.summary}\n\n"
                        f"Черновик ответа:\n{item.draft_text}"
                    )
                    await bot.send_message(
                        chat_id=boss.telegram_id,
                        text=card[:4000],
                        reply_markup=decision_kb(item.id),
                    )

                await repo.mark_email_processed(boss.id, mail.message_id)


async def check_due_tasks(bot: Bot, mail_client: MailClient) -> None:
    horizon = datetime.now() + timedelta(hours=2)

    async with async_session_factory() as session:
        repo = Repository(session)
        due_tasks = await repo.get_due_tasks(horizon)

        for task in due_tasks:
            boss = await repo.get_boss_by_id(task.boss_id)
            deadline_str = task.deadline.strftime("%d.%m %H:%M")

            await mail_client.send_email(
                to_emails=[task.assignee_email],
                subject=f"Напоминание о сроке задачи: {task.title}",
                body=(
                    f"Здравствуйте, {task.assignee_name}!\n"
                    f"Напоминаем, что срок по задаче «{task.title}» — {deadline_str}.\n"
                    f"Пожалуйста, сообщите текущий статус."
                ),
            )

            if boss:
                await bot.send_message(
                    chat_id=boss.telegram_id,
                    text=(
                        f"⏰ Контроль срока задачи:\n"
                        f"• {task.title}\n"
                        f"Исполнитель: {task.assignee_name} ({task.assignee_email})\n"
                        f"Дедлайн: {deadline_str}"
                    ),
                )

            await repo.mark_task_reminded(task.id)


def create_scheduler(
    bot: Bot, agent: AIAgentProtocol, mail_client: MailClient
) -> AsyncIOScheduler:
    scheduler = AsyncIOScheduler(timezone=ZoneInfo(settings.timezone))
    scheduler.add_job(run_morning_digests, "cron", hour=9, minute=0, args=[bot, agent])
    scheduler.add_job(
        check_incoming_emails, "interval", minutes=2, args=[bot, agent, mail_client]
    )
    scheduler.add_job(check_due_tasks, "interval", minutes=5, args=[bot, mail_client])
    return scheduler