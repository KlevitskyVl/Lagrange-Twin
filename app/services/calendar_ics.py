from datetime import datetime, timedelta, timezone
from uuid import uuid4
from zoneinfo import ZoneInfo

from icalendar import Calendar, Event, vCalAddress, vText

from app.core.config import settings
from app.core.contracts import MeetingItem


def _to_ics_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=ZoneInfo(settings.timezone))
    return dt.astimezone(timezone.utc)


def build_meeting_ics(
    meeting: MeetingItem,
    organizer_email: str,
    organizer_name: str = "",
) -> bytes:
    cal = Calendar()
    cal.add("prodid", "-//Lagrange-Twin//Meeting Invite//RU")
    cal.add("version", "2.0")
    cal.add("method", "REQUEST")

    start_utc = _to_ics_utc(meeting.start_time)
    end_utc = start_utc + timedelta(minutes=meeting.duration_minutes)

    event = Event()
    event.add("uid", f"{uuid4()}@lagrange-twin")
    event.add("summary", meeting.title)
    event.add("dtstart", start_utc)
    event.add("dtend", end_utc)
    event.add("dtstamp", datetime.now(timezone.utc))
    if meeting.agenda:
        event.add("description", meeting.agenda)

    organizer = vCalAddress(f"MAILTO:{organizer_email}")
    if organizer_name:
        organizer.params["cn"] = vText(organizer_name)
    event.add("organizer", organizer)

    for addr in meeting.participants_emails:
        attendee = vCalAddress(f"MAILTO:{addr}")
        attendee.params["ROLE"] = vText("REQ-PARTICIPANT")
        attendee.params["PARTSTAT"] = vText("NEEDS-ACTION")
        attendee.params["RSVP"] = vText("TRUE")
        event.add("attendee", attendee, encode=0)

    cal.add_component(event)
    return cal.to_ical()