from datetime import datetime, timedelta
from uuid import uuid4

from icalendar import Calendar, Event, vCalAddress, vText

from app.core.contracts import MeetingItem


def build_meeting_ics(
    meeting: MeetingItem,
    organizer_email: str,
    organizer_name: str = "",
) -> bytes:
    cal = Calendar()
    cal.add("prodid", "-//Lagrange-Twin//Meeting Invite//RU")
    cal.add("version", "2.0")
    cal.add("method", "REQUEST")

    event = Event()
    event.add("uid", f"{uuid4()}@lagrange-twin")
    event.add("summary", meeting.title)
    event.add("dtstart", meeting.start_time)
    event.add("dtend", meeting.start_time + timedelta(minutes=meeting.duration_minutes))
    event.add("dtstamp", datetime.now())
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