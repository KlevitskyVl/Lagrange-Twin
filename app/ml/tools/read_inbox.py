import email
import imaplib
from email.header import decode_header

from langchain.tools import tool
from langchain_core.runnables import RunnableConfig

from app.ml.tools.mail_creds import get_user_mail_creds


def _decode_str(value: str | None) -> str:
    if not value:
        return ""
    parts = []
    for chunk, enc in decode_header(value):
        if isinstance(chunk, bytes):
            parts.append(chunk.decode(enc or "utf-8", errors="replace"))
        else:
            parts.append(chunk)
    return "".join(parts)


def _extract_body(msg: email.message.Message) -> str:
    if msg.is_multipart():
        for part in msg.walk():
            if part.get_content_type() == "text/plain" and not part.get_filename():
                payload = part.get_payload(decode=True)
                if payload:
                    charset = part.get_content_charset() or "utf-8"
                    return payload.decode(charset, errors="replace").strip()
        return ""

    payload = msg.get_payload(decode=True)
    if not payload:
        return ""
    charset = msg.get_content_charset() or "utf-8"
    return payload.decode(charset, errors="replace").strip()


@tool
def read_inbox(config: RunnableConfig, limit: int = 5) -> str:
    """Read the latest emails from the user's inbox."""
    creds = get_user_mail_creds(config)
    if not creds.user or not creds.password:
        return "Почта не подключена. Укажите email и пароль приложения в /setup."

    try:
        with imaplib.IMAP4_SSL(creds.imap_host) as mail:
            mail.login(creds.user, creds.password)
            mail.select("INBOX")

            _, data = mail.search(None, "ALL")
            ids = data[0].split()
            if not ids:
                return "Inbox is empty."

            output: list[str] = []
            for msg_id in ids[-limit:][::-1]:
                _, msg_data = mail.fetch(msg_id, "(RFC822)")
                raw = msg_data[0][1]
                if not isinstance(raw, bytes):
                    continue

                msg = email.message_from_bytes(raw)
                sender = _decode_str(msg.get("From"))
                subject = _decode_str(msg.get("Subject")) or "(без темы)"
                date = msg.get("Date", "")
                body = _extract_body(msg)[:500]

                output.append(
                    f"From: {sender}\nDate: {date}\nSubject: {subject}\n\n{body}"
                )

            return "\n\n---\n\n".join(output) if output else "No readable emails found."
    except Exception as exc:
        return f"Failed to read inbox ({creds.user}): {exc}"