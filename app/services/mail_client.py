import asyncio
import email
import imaplib
import logging
import smtplib
from datetime import datetime
from email import encoders
from email.header import Header, decode_header
from email.mime.base import MIMEBase
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from email.utils import parseaddr, parsedate_to_datetime
from zoneinfo import ZoneInfo

from app.core.config import settings
from app.core.contracts import IncomingEmail

logger = logging.getLogger(__name__)


def _decode_mime(value: str | None) -> str:
    if not value:
        return ""
    parts = []
    for chunk, charset in decode_header(value):
        if isinstance(chunk, bytes):
            parts.append(chunk.decode(charset or "utf-8", errors="replace"))
        else:
            parts.append(chunk)
    return "".join(parts)


def _extract_body(msg: email.message.Message) -> str:
    if msg.is_multipart():
        for part in msg.walk():
            if part.get_content_type() == "text/plain" and "attachment" not in str(
                part.get("Content-Disposition", "")
            ):
                payload = part.get_payload(decode=True)
                if payload:
                    return payload.decode(part.get_content_charset() or "utf-8", errors="replace")
        return ""

    payload = msg.get_payload(decode=True)
    if not payload:
        return ""
    return payload.decode(msg.get_content_charset() or "utf-8", errors="replace")


def _parse_date(raw_date: str | None) -> datetime:
    tz = ZoneInfo(settings.timezone)
    try:
        dt = parsedate_to_datetime(raw_date) if raw_date else None
    except (TypeError, ValueError):
        dt = None

    if dt is None:
        return datetime.now(tz).replace(tzinfo=None)
    if dt.tzinfo is not None:
        return dt.astimezone(tz).replace(tzinfo=None)
    return dt


class MailClient:
    def __init__(self) -> None:
        self.imap_host = settings.mail_imap_host
        self.smtp_host = settings.mail_smtp_host
        self.smtp_port = settings.mail_smtp_port
        self.user = settings.mail_user
        self.password = settings.mail_password

    @property
    def is_smtp_configured(self) -> bool:
        return bool(self.smtp_host and self.user and self.password)

    @property
    def is_imap_configured(self) -> bool:
        return bool(self.imap_host and self.user and self.password)

    async def send_email(
        self,
        to_emails: list[str],
        subject: str,
        body: str,
        ics_content: bytes | None = None,
        ics_filename: str = "invite.ics",
    ) -> bool:
        recipients = [addr.strip() for addr in to_emails if addr and addr.strip()]
        if not recipients:
            return False

        if not self.is_smtp_configured:
            logger.info("SMTP не настроен, пропуск отправки: to=%s subject=%s", recipients, subject)
            return False

        try:
            await asyncio.to_thread(
                self._send_sync, recipients, subject, body, ics_content, ics_filename
            )
            return True
        except Exception:
            logger.exception("Ошибка отправки письма: to=%s subject=%s", recipients, subject)
            return False

    def _send_sync(
        self,
        recipients: list[str],
        subject: str,
        body: str,
        ics_content: bytes | None,
        ics_filename: str,
    ) -> None:
        msg = MIMEMultipart("mixed")
        msg["From"] = self.user
        msg["To"] = ", ".join(recipients)
        msg["Subject"] = Header(subject, "utf-8")
        msg.attach(MIMEText(body, "plain", "utf-8"))

        if ics_content:
            ics_part = MIMEBase("text", "calendar", method="REQUEST", name=ics_filename)
            ics_part.set_payload(ics_content)
            encoders.encode_base64(ics_part)
            ics_part.add_header("Content-Disposition", f'attachment; filename="{ics_filename}"')
            msg.attach(ics_part)

        if self.smtp_port == 465:
            with smtplib.SMTP_SSL(self.smtp_host, self.smtp_port, timeout=15) as server:
                server.login(self.user, self.password)
                server.sendmail(self.user, recipients, msg.as_string())
        else:
            with smtplib.SMTP(self.smtp_host, self.smtp_port, timeout=15) as server:
                server.starttls()
                server.login(self.user, self.password)
                server.sendmail(self.user, recipients, msg.as_string())

    async def fetch_unread(self, limit: int = 10) -> list[IncomingEmail]:
        if not self.is_imap_configured:
            return []
        try:
            return await asyncio.to_thread(self._fetch_unread_sync, limit)
        except Exception:
            logger.exception("Ошибка чтения входящей почты по IMAP")
            return []

    def _fetch_unread_sync(self, limit: int) -> list[IncomingEmail]:
        result: list[IncomingEmail] = []
        with imaplib.IMAP4_SSL(self.imap_host, timeout=15) as client:
            client.login(self.user, self.password)
            client.select("INBOX")
            status, data = client.search(None, "UNSEEN")
            if status != "OK" or not data or not data[0]:
                return result

            uid_list = data[0].split()[-limit:]
            for uid in uid_list:
                status, msg_data = client.fetch(uid, "(BODY.PEEK[])")
                if status != "OK" or not msg_data or not isinstance(msg_data[0], tuple):
                    continue

                raw = msg_data[0][1]
                msg = email.message_from_bytes(raw)
                message_id = (msg.get("Message-ID") or f"uid-{uid.decode()}").strip()
                raw_name, sender_email = parseaddr(msg.get("From", ""))
                sender_name = _decode_mime(raw_name) or sender_email
                subject = _decode_mime(msg.get("Subject")) or "(без темы)"
                body = _extract_body(msg).strip()
                received_at = _parse_date(msg.get("Date"))

                result.append(
                    IncomingEmail(
                        message_id=message_id,
                        sender_email=sender_email,
                        sender_name=sender_name,
                        subject=subject,
                        body=body,
                        received_at=received_at,
                    )
                )

        return result