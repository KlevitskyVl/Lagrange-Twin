import smtplib
from email.message import EmailMessage

from langchain.tools import tool

from app.core.config import settings


@tool
def send_email(to: str, subject: str, body: str) -> str:
    """Send an email to the specified recipient with a subject and body."""
    message = EmailMessage()
    message["From"] = settings.mail.smtp_user
    message["To"] = to
    message["Subject"] = subject
    message.set_content(body)

    with smtplib.SMTP_SSL(
        settings.mail.smtp_host, settings.mail.smtp_port
    ) as smtp:
        smtp.login(settings.mail.smtp_user, settings.mail.smtp_password)
        smtp.send_message(message)

    return f"Email successfully sent to {to}"