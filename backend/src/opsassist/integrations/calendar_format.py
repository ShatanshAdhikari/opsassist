"""A compact plain-text rendering of calendar events, written for the model to read.

Same reasons as `gmail_format`: a small local model reads a short plain layout far better than
JSON. Dates are written out with weekdays here, so the model never has to work one out.

Invitations are untrusted. Whitespace inside every field is collapsed, so a title or description
cannot start a line of its own and pass itself off as another event in this layout.
"""

from __future__ import annotations

from datetime import date, datetime, timedelta
from typing import Any

DESCRIPTION_CHARS = 300


def _flat(value: Any) -> str:
    return " ".join(str(value or "").split())


def _day(value: date) -> str:
    return f"{value:%a} {value.isoformat()}"


def _parse_date(value: Any) -> date | None:
    try:
        return date.fromisoformat(str(value))
    except ValueError:
        return None


def _parse_time(value: Any) -> datetime | None:
    try:
        return datetime.fromisoformat(str(value))
    except ValueError:
        return None


def _span(start: dict[str, Any], end: dict[str, Any]) -> str:
    if start.get("all_day"):
        first = _parse_date(start.get("date"))
        # Google's all-day end date is the day after the last one.
        last_exclusive = _parse_date(end.get("date"))
        if first is None:
            return "unknown date, all day"
        last = last_exclusive - timedelta(days=1) if last_exclusive else first
        if last <= first:
            return f"{_day(first)}, all day"
        return f"{_day(first)} to {_day(last)}, all day"
    begin, finish = _parse_time(start.get("date_time")), _parse_time(end.get("date_time"))
    if begin is None:
        return "unknown time"
    if finish is None:
        return f"{_day(begin.date())} {begin:%H:%M}"
    if finish.date() == begin.date():
        return f"{_day(begin.date())} {begin:%H:%M} to {finish:%H:%M}"
    return f"{_day(begin.date())} {begin:%H:%M} to {_day(finish.date())} {finish:%H:%M}"


def _who(person: dict[str, Any] | None) -> str:
    if not person:
        return ""
    name, email = _flat(person.get("name")), _flat(person.get("email"))
    if person.get("is_me"):
        return "you"
    if name and email:
        return f"{name} <{email}>"
    return name or email


_TYPES = {
    "outOfOffice": "out of office",
    "focusTime": "focus time",
    "workingLocation": "working location",
}


def _event_line(number: int, event: dict[str, Any]) -> str:
    parts = [f"Event {number}: {_span(event.get('start') or {}, event.get('end') or {})}:"]
    parts.append(_flat(event.get("title")) or "(no title)")
    details = []
    if event.get("event_type") in _TYPES:
        details.append(_TYPES[event["event_type"]])
    if event.get("status") == "tentative":
        details.append("tentative")
    if event.get("location"):
        details.append(f"location: {_flat(event['location'])}")
    organizer = _who(event.get("organizer"))
    if organizer:
        details.append(f"organizer: {organizer}")
    count = int(event.get("attendee_count") or 0)
    if count:
        details.append(f"{count} guests")
    details.append(f"your response: {_flat(event.get('my_response')) or 'unknown'}")
    if event.get("recurring"):
        details.append("repeats")
    if event.get("shows_as_free"):
        details.append("shows as free")
    if event.get("has_video_call"):
        details.append("video call")
    line = f"{parts[0]} {parts[1]} ({'; '.join(details)})"
    description = _flat(event.get("description"))
    if description:
        cut = len(description) > DESCRIPTION_CHARS or bool(event.get("description_truncated"))
        shown = description[:DESCRIPTION_CHARS].rstrip()
        line += f". Description: {shown}{' [cut]' if cut else ''}"
    return line


def render_events(data: dict[str, Any]) -> str:
    """Render the dict built by the events_list tool. Expects already-redacted data."""
    events = data.get("events") or []
    first = _parse_date(data.get("first_day"))
    days = int(data.get("days") or 0)
    lines = [f"Calendar: {_flat(data.get('calendar'))}. Time zone: {_flat(data.get('time_zone'))}."]
    if not data.get("time_zone_known", True):
        lines.append("The calendar's time zone is unknown here, so times are in UTC.")
    if first is not None and days:
        last = first + timedelta(days=days - 1)
        span = _day(first) if days == 1 else f"{_day(first)} to {_day(last)}"
        lines.append(f"Range: {span}, {days} days. Events: {len(events)}.")
    if data.get("query"):
        lines.append(f"Only events matching: {_flat(data['query'])}")
    if data.get("more_results_exist"):
        lines.append("More events fall in this range than are shown here.")
    lines.extend(_event_line(index, event) for index, event in enumerate(events, start=1))
    if not events:
        lines.append("No events in this range.")
    return "\n".join(lines)
