from django.conf import settings
from icalendar import Calendar
from icalendar import Event as IcsEvent


def build_ics(event, include_location: bool) -> bytes:
    cal = Calendar()
    cal.add("prodid", "-//Addakhana//WMBD//BN")
    cal.add("version", "2.0")
    item = IcsEvent()
    item.add("uid", f"{event.slug}@addakhana")
    item.add("summary", event.title)
    item.add("dtstart", event.start_at)
    item.add("dtend", event.end_at)
    item.add("url", f"{settings.TOOL_URL}{event.get_absolute_url()}")
    if include_location and event.venue_display:
        item.add("location", event.venue_display)
    description = event.intro or ""
    if event.agenda_items:
        description += "\n\n" + "\n".join(f"• {line}" for line in event.agenda_items)
    item.add("description", description.strip())
    if event.status == event.Status.CANCELLED:
        item.add("status", "CANCELLED")
    cal.add_component(item)
    return cal.to_ical()
