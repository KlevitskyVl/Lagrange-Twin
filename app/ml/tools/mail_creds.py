from dataclasses import dataclass

import psycopg
from langchain_core.runnables import RunnableConfig

from app.core.config import settings

# Автоопределение серверов по домену: (smtp_host, smtp_port, imap_host)
DOMAIN_SERVERS: dict[str, tuple[str, int, str]] = {
    "yandex.ru": ("smtp.yandex.ru", 465, "imap.yandex.ru"),
    "ya.ru": ("smtp.yandex.ru", 465, "imap.yandex.ru"),
    "yandex.com": ("smtp.yandex.ru", 465, "imap.yandex.ru"),
    "yandex.by": ("smtp.yandex.ru", 465, "imap.yandex.ru"),
    "yandex.kz": ("smtp.yandex.ru", 465, "imap.yandex.ru"),
    "mail.ru": ("smtp.mail.ru", 465, "imap.mail.ru"),
    "inbox.ru": ("smtp.mail.ru", 465, "imap.mail.ru"),
    "list.ru": ("smtp.mail.ru", 465, "imap.mail.ru"),
    "bk.ru": ("smtp.mail.ru", 465, "imap.mail.ru"),
    "internet.ru": ("smtp.mail.ru", 465, "imap.mail.ru"),
    "gmail.com": ("smtp.gmail.com", 465, "imap.gmail.com"),
    "googlemail.com": ("smtp.gmail.com", 465, "imap.gmail.com"),
    "rambler.ru": ("smtp.rambler.ru", 465, "imap.rambler.ru"),
}


@dataclass(frozen=True)
class MailCreds:
    user: str
    password: str
    smtp_host: str
    smtp_port: int
    imap_host: str


def _resolve_hosts(email_addr: str) -> tuple[str, int, str]:
    domain = email_addr.rsplit("@", 1)[-1].lower().strip()
    if domain in DOMAIN_SERVERS:
        return DOMAIN_SERVERS[domain]
    # Для корпоративных доменов (например, Яндекс 360) берём хосты из .env
    return settings.mail.smtp_host, settings.mail.smtp_port, settings.mail.imap_host


def _extract_tg_id(config: RunnableConfig | None) -> int | None:
    cfg = (config or {}).get("configurable") or {}
    if cfg.get("user_id") is not None:
        return int(cfg["user_id"])

    thread_id = str(cfg.get("thread_id", ""))
    if thread_id.startswith("tg_") and thread_id[3:].isdigit():
        return int(thread_id[3:])
    return None


def get_user_mail_creds(config: RunnableConfig | None) -> MailCreds:
    tg_id = _extract_tg_id(config)
    if tg_id is not None:
        db_url = settings.database_url.replace("postgresql+asyncpg://", "postgresql://")
        try:
            with psycopg.connect(db_url) as conn:
                row = conn.execute(
                    "SELECT email, mail_password FROM bosses WHERE telegram_id = %s",
                    (tg_id,),
                ).fetchone()
            if row and row[0] and row[1]:
                smtp_host, smtp_port, imap_host = _resolve_hosts(row[0])
                return MailCreds(
                    user=row[0],
                    password=row[1],
                    smtp_host=smtp_host,
                    smtp_port=smtp_port,
                    imap_host=imap_host,
                )
        except Exception:
            pass

    # Fallback на общие настройки из .env, если юзер не задал свой пароль
    return MailCreds(
        user=settings.mail.smtp_user,
        password=settings.mail.smtp_password,
        smtp_host=settings.mail.smtp_host,
        smtp_port=settings.mail.smtp_port,
        imap_host=settings.mail.imap_host,
    )