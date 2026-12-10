"""Read-only Google Calendar tools, as a native provider behind the tool contract.

One tool, `events_list`, over the person's primary calendar only. Shared and subscribed calendars
are left out: they can hold other people's schedules, and nobody has asked for them yet.

Anyone can send an invitation, so titles, descriptions and locations are untrusted data, the same as
mail. Descriptions are reduced to plain text. Date ranges and times are worked out here, in the
calendar's own time zone, so the model never does date arithmetic.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from typing import Any
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from opsassist.integrations.calendar_format import render_events
from opsassist.integrations.google_deps import GoogleDeps, GoogleProduct, with_api
from opsassist.integrations.google_oauth import (
    GoogleApi,
    GoogleConnection,
    GoogleNotFound,
    GoogleRejected,
)
from opsassist.integrations.html_text import html_to_text
from opsassist.observability import redact_secrets, redact_tree
from opsassist.tools.base import (
    DefinitionChanged,
    ServerKind,
    ToolDescriptor,
    ToolMissing,
    ToolOutput,
)

CALENDAR_READONLY_SCOPE = "https://www.googleapis.com/auth/calendar.readonly"
_PRIMARY = "/calendar/v3/calendars/primary"
_DEFAULT_DAYS = 7
_MAX_DAYS = 31
_DEFAULT_EVENTS = 25
_MAX_EVENTS = 50
_DESCRIPTION_CHARS = 1000
_MAX_ATTENDEES_LISTED = 15
_READ_ONLY = {"read_only_hint": True, "destructive_hint": False, "open_world_hint": True}
_RESPONSES = {
    "accepted": "accepted",
    "declined": "declined",
    "tentative": "maybe",
    "needsAction": "not answered",
}

TOOLS: dict[str, ToolDescriptor] = {
    tool.name: tool
    for tool in (
        ToolDescriptor(
            name="events_list",
            description=(
                "List events on this person's own Google Calendar for a range of days, with "
                "times in the calendar's time zone, attendees and this person's response. Live "
                "data. start_date is YYYY-MM-DD and defaults to today. days counts from "
                "start_date, default 7. For past events, choose an earlier start_date. query "
                "matches words in event titles, descriptions, locations and attendees. Leave "
                "query out unless the question names such words. Never put dates or time "
                "phrases such as 'this week' or 'tomorrow' in query: use start_date and days."
            ),
            input_schema={
                "type": "object",
                "properties": {
                    "start_date": {
                        "type": "string",
                        "pattern": r"^\d{4}-\d{2}-\d{2}$",
                    },
                    "days": {"type": "integer", "minimum": 1, "maximum": _MAX_DAYS},
                    "query": {"type": "string", "minLength": 1, "maxLength": 200},
                    "limit": {"type": "integer", "minimum": 1, "maximum": _MAX_EVENTS},
                },
                "additionalProperties": False,
            },
            annotations=_READ_ONLY,
        ),
    )
}


class _ToolRefusal(Exception):
    """A tool-level answer written by this module, safe to return to the caller."""


@dataclass(frozen=True)
class Window:
    zone: ZoneInfo
    zone_name: str
    zone_known: bool
    first_day: date
    days: int

    @property
    def start(self) -> datetime:
        return datetime.combine(self.first_day, time.min, self.zone)

    @property
    def end(self) -> datetime:
        return datetime.combine(self.first_day + timedelta(days=self.days), time.min, self.zone)


def calendar_zone(name: Any) -> tuple[ZoneInfo, str, bool]:
    """The calendar's zone, or UTC when Google names one this machine does not know."""
    if isinstance(name, str) and name:
        try:
            return ZoneInfo(name), name, True
        except (ZoneInfoNotFoundError, ValueError):
            pass
    return ZoneInfo("UTC"), "UTC", False


def window(arguments: dict[str, Any], zone_name: Any, now: datetime) -> Window:
    zone, name, known = calendar_zone(zone_name)
    raw = arguments.get("start_date")
    if raw is None:
        first = now.astimezone(zone).date()
    else:
        try:
            first = date.fromisoformat(str(raw))
        except ValueError as exc:
            raise _ToolRefusal(f"start_date {raw} is not a real date.") from exc
    return Window(zone, name, known, first, int(arguments.get("days", _DEFAULT_DAYS)))


def _when(value: dict[str, Any] | None, zone: ZoneInfo) -> dict[str, Any]:
    """Google gives `date` for all-day events and `dateTime` otherwise. Times move to `zone`."""
    value = value or {}
    if value.get("date"):
        return {"date": str(value["date"]), "all_day": True}
    raw = value.get("dateTime")
    if not raw:
        return {"all_day": False}
    try:
        moment = datetime.fromisoformat(str(raw).replace("Z", "+00:00"))
    except ValueError:
        return {"all_day": False}
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=UTC)
    return {"date_time": moment.astimezone(zone).isoformat(), "all_day": False}


def _person(item: dict[str, Any] | None) -> dict[str, Any] | None:
    if not item:
        return None
    return {
        "email": item.get("email"),
        "name": item.get("displayName"),
        "is_me": bool(item.get("self")),
    }


def _description(raw: Any) -> tuple[str, bool]:
    text = str(raw or "")
    if "<" in text and ">" in text:
        text = html_to_text(text)
    text = text.strip()
    return text[:_DESCRIPTION_CHARS], len(text) > _DESCRIPTION_CHARS


def event_summary(event: dict[str, Any], zone: ZoneInfo) -> dict[str, Any]:
    attendees = [item for item in event.get("attendees") or [] if isinstance(item, dict)]
    mine = next((item for item in attendees if item.get("self")), None)
    organizer = _person(event.get("organizer"))
    description, cut = _description(event.get("description"))
    if mine is not None:
        response = _RESPONSES.get(str(mine.get("responseStatus")), "unknown")
    elif organizer is not None and organizer["is_me"]:
        response = "organizer"
    else:
        # No guest list, as for an event on one's own calendar with nobody invited.
        response = "no guests"
    return {
        "event_id": event.get("id"),
        "url": event.get("htmlLink"),
        "title": event.get("summary"),
        "status": event.get("status"),
        "event_type": event.get("eventType", "default"),
        "start": _when(event.get("start"), zone),
        "end": _when(event.get("end"), zone),
        "location": event.get("location"),
        "organizer": organizer,
        "my_response": response,
        "attendee_count": len(attendees),
        "attendees": [_person(item) for item in attendees[:_MAX_ATTENDEES_LISTED]],
        "recurring": bool(event.get("recurringEventId")),
        "shows_as_free": event.get("transparency") == "transparent",
        "has_video_call": bool(event.get("hangoutLink") or event.get("conferenceData")),
        "description": description,
        "description_truncated": cut,
    }


class CalendarToolProvider:
    def __init__(self, deps: GoogleDeps, workspace_id: uuid.UUID, connection_id: uuid.UUID) -> None:
        self._deps = deps
        self._workspace_id = workspace_id
        self._connection_id = connection_id

    async def discover(self, *, timeout_seconds: float) -> list[ToolDescriptor]:
        await self.verify(timeout_seconds=timeout_seconds)
        return list(TOOLS.values())

    async def verify(self, *, timeout_seconds: float) -> None:
        """Prove the sign-in still works, by reading the primary calendar's settings."""

        async def check(api: GoogleApi, _connection: GoogleConnection) -> None:
            await api.get(_PRIMARY)

        await with_api(self._deps, self._workspace_id, self._connection_id, check, timeout_seconds)

    async def invoke(
        self,
        name: str,
        arguments: dict[str, Any],
        *,
        expected_hash: str,
        timeout_seconds: float,
    ) -> ToolOutput:
        descriptor = TOOLS.get(name)
        if descriptor is None:
            raise ToolMissing()
        if descriptor.definition_hash != expected_hash:
            raise DefinitionChanged(descriptor)

        async def run(api: GoogleApi, connection: GoogleConnection) -> ToolOutput:
            try:
                return await self._events_list(api, connection, arguments)
            except _ToolRefusal as exc:
                return ToolOutput(text=str(exc), structured=None, is_error=True)
            except GoogleNotFound:
                return ToolOutput(
                    text="Google Calendar reports no primary calendar for this account.",
                    structured=None,
                    is_error=True,
                )
            except GoogleRejected:
                return ToolOutput(
                    text="Google Calendar could not process this request.",
                    structured=None,
                    is_error=True,
                )

        return await with_api(
            self._deps, self._workspace_id, self._connection_id, run, timeout_seconds
        )

    async def _events_list(
        self, api: GoogleApi, connection: GoogleConnection, arguments: dict[str, Any]
    ) -> ToolOutput:
        calendar = await api.get(_PRIMARY)
        span = window(arguments, calendar.get("timeZone"), datetime.now(UTC))
        params: dict[str, Any] = {
            "timeMin": span.start.isoformat(),
            "timeMax": span.end.isoformat(),
            # Recurring events come back as their single occurrences, in time order.
            "singleEvents": "true",
            "orderBy": "startTime",
            "maxResults": arguments.get("limit", _DEFAULT_EVENTS),
            "timeZone": span.zone_name,
        }
        if arguments.get("query"):
            params["q"] = arguments["query"]
        listed = await api.get(f"{_PRIMARY}/events", params)
        events = [
            event_summary(item, span.zone)
            for item in listed.get("items") or []
            if isinstance(item, dict) and item.get("status") != "cancelled"
        ]
        data = {
            "calendar": connection.address,
            "time_zone": span.zone_name,
            # False when Google named a zone this machine lacks, so times are shown in UTC.
            "time_zone_known": span.zone_known,
            "first_day": span.first_day.isoformat(),
            "days": span.days,
            "query": arguments.get("query"),
            "events": events,
            # Absent results must not read as "the rest of the range is free".
            "more_results_exist": bool(listed.get("nextPageToken")),
        }
        return self._finish(f"{len(events)} events returned.", data)

    def _finish(self, summary: str, data: dict[str, Any]) -> ToolOutput:
        max_chars = self._deps.settings.tool_max_output_chars
        redacted = redact_tree(data)
        # Rendered from the redacted data, so the model's copy holds no secret the JSON lost.
        rendered = redact_secrets(render_events(redacted))
        return ToolOutput(
            text=redact_secrets(summary),
            structured=redacted,
            is_error=False,
            truncated=len(rendered) > max_chars,
            model_text=rendered[:max_chars],
        )


CALENDAR = GoogleProduct(
    provider="google_calendar",
    label="Google Calendar",
    kind=ServerKind.GOOGLE_CALENDAR,
    slug="calendar",
    scope=CALENDAR_READONLY_SCOPE,
    api_url=lambda settings: settings.calendar_api_url,
    max_response_bytes=lambda settings: settings.calendar_max_response_bytes,
    # The primary calendar's ID is the account's address.
    identity_path=_PRIMARY,
    identity_field="id",
    tools=TOOLS,
    make_provider=lambda deps, workspace_id, connection_id: CalendarToolProvider(
        deps, workspace_id, connection_id
    ),
)
