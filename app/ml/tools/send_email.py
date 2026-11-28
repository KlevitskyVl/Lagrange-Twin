import smtplib
from email.message import EmailMessage

from langchain.tools import tool
from langchain_core.runnables import RunnableConfig

from app.ml.tools.mail_creds import get_user_mail_creds


@tool
def send_email(to: str, subject: str, body: str, config: RunnableConfig) -> str:
    """Send an email to the specified recipient with a subject and body."""
    creds = get_user_mail_creds(config)
    if not creds.user or not creds.password:
        return "Почта не подключена. Укажите email и пароль приложения в /setup."

    message = EmailMessage()
    message["From"] = creds.user
    message["To"] = to
    message["Subject"] = subject
    message.set_content(body)

    try:
        with smtplib.SMTP_SSL(creds.smtp_host, creds.smtp_port, timeout=15) as smtp:
            smtp.login(creds.user, creds.password)
            smtp.send_message(message)
        return f"Email successfully sent from {creds.user} to {to}"
    except Exception as exc:
        return f"Failed to send email: {exc}"