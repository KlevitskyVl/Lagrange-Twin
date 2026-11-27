import os

from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from google.auth.transport.requests import Request
from googleapiclient.discovery import build
import base64
from email.utils import parseaddr
from langchain.tools import tool

SCOPES = [
    "https://www.googleapis.com/auth/gmail.readonly"
]

def get_gmail_service():
    creds = None

    if os.path.exists("token.json"):
        creds = Credentials.from_authorized_user_file(
            "token.json", SCOPES
        )

    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())
        else:
            flow = InstalledAppFlow.from_client_secrets_file(
                "credentials.json", SCOPES
            )
            creds = flow.run_local_server(port=0)

        with open("token.json", "w") as token:
            token.write(creds.to_json())

    return build("gmail", "v1", credentials=creds)


gmail_service = get_gmail_service()


def extract_email_body(payload):

    mime_type = payload.get("mimeType", "")

    if mime_type == "text/plain":
        data = payload.get("body", {}).get("data")

        if data:
            decoded = base64.urlsafe_b64decode(
                data + "=" * (-len(data) % 4)
            )
            return decoded.decode("utf-8", errors="replace")

    for part in payload.get("parts", []):
        body = extract_email_body(part)
        if body:
            return body

    return ""

@tool
def read_inbox() -> list:
    limit = 80


    response = (
        gmail_service.users()
        .messages()
        .list(
            userId="me",
            labelIds=["INBOX"],
            q="is:unread",
            maxResults=limit
        )
        .execute()
    )

    message_ids = response.get("messages", [])

    emails = []

    for item in message_ids:
        msg = (
            gmail_service.users()
            .messages()
            .get(
                userId="me",
                id=item["id"],
                format="full"
            )
            .execute()
        )

        payload = msg.get("payload", {})
        headers = payload.get("headers", [])

        header_map = {
            h["name"].lower(): h["value"]
            for h in headers
        }

        sender = header_map.get("from", "Unknown")
        subject = header_map.get("subject", "No subject")
        date = header_map.get("date", "Unknown")

        emails.append({
            "id": item["id"],
            "sender": sender,
            "subject": subject,
            "date": date,
            "body": extract_email_body(payload)[:5000]
        })

    return emails


