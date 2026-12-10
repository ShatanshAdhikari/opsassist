"""Compact plain-text renderings of Gmail search results and threads, written for the model to read.

The raw search result is JSON with every header, label and ID, about 5,000 tokens for five threads.
A small local model read that slowly and then reported it held nothing (docs/PROGRESS.md,
2026-11-17). This keeps only what a summary needs. The full JSON still goes to API callers.

Mail is untrusted. Whitespace inside every field is collapsed, so a subject or body cannot start a
line of its own and pass itself off as another conversation or message in this layout.
"""

from __future__ import annotations

import re
from typing import Any

SNIPPET_CHARS = 500
MESSAGES_SHOWN = 5
# Conversations that do not await a reply get their newest message only, this short. Ten full
# conversations were about 4,000 tokens, and every small local model then answered "not found"
# or failed citation checks (docs/PROGRESS.md, 2026-12-09).
BRIEF_CHARS = 150

# One whole conversation. The model's tool context holds 16,000 characters by default
# (assistant_max_tool_context_chars), and raw JSON for a long thread was many times that.
THREAD_BODY_BUDGET = 10_000
THREAD_RECENT_MESSAGES = 3
THREAD_RECENT_CHARS = 2_000
THREAD_OLDER_CHARS = 400

# "On Tue, 17 Nov 2026 at 14:24, Ann <ann@example.test> wrote:" and similar. The quoted text
# below it repeats earlier messages, which the thread rendering already shows.
_QUOTE_HEADER = re.compile(r"^\s*On\b.{0,300}\bwrote:\s*$", re.IGNORECASE)


def _flat(value: Any) -> str:
    return " ".join(str(value or "").split())


def _snippet(body: Any, clipped_before: bool, limit: int = SNIPPET_CHARS) -> str:
    text = _flat(body)
    if len(text) > limit:
        return text[:limit].rstrip() + " [cut]"
    return text + (" [cut]" if clipped_before and text else "")


def strip_quoted(body: str) -> tuple[str, bool]:
    """Drop quoted earlier mail: lines starting with ">" and everything after an "On ... wrote:".

    Returns the text and whether anything was dropped. Only the rendering for the model uses
    this. The JSON keeps the body as Gmail gave it.
    """
    kept: list[str] = []
    dropped = False
    for line in body.splitlines():
        if _QUOTE_HEADER.match(line):
            dropped = True
            break
        if line.lstrip().startswith(">"):
            dropped = True
            continue
        kept.append(line)
    return "\n".join(kept).strip(), dropped


def _message_line(
    number: int, message: dict[str, Any], *, limit: int = SNIPPET_CHARS, unquote: bool = False
) -> str:
    marks = []
    if message.get("from_me"):
        marks.append("sent by the mailbox owner")
    if message.get("automated"):
        marks.append("automated sender")
    if message.get("mailing_list"):
        marks.append("mailing list")
    if message.get("is_draft"):
        marks.append("unsent draft")
    if message.get("unread"):
        marks.append("unread")
    names = [_flat(item.get("filename")) for item in message.get("attachments") or []]
    attachments = [name for name in names if name]
    if attachments:
        marks.append("attachments: " + ", ".join(attachments))
    raw_body = str(message.get("body") or "")
    if unquote:
        raw_body, quoted = strip_quoted(raw_body)
        if quoted:
            marks.append("quoted earlier mail left out")
    mark_text = f" ({'; '.join(marks)})" if marks else ""
    body = _snippet(raw_body, bool(message.get("body_truncated")), limit)
    sender = _flat(message.get("from")) or "unknown sender"
    date = _flat(message.get("date")) or "unknown date"
    return f"  Message {number}, {date}, from {sender}{mark_text}: {body or '(no text)'}"


def _yes_no(value: Any) -> str:
    return "yes" if value else "no"


def _reply_state(thread: dict[str, Any]) -> str:
    if thread.get("awaiting_reply"):
        return "Awaiting a reply: yes, someone else wrote last."
    if thread.get("last_message_automated"):
        return "Awaiting a reply: no, the last message is from an automated sender."
    if thread.get("last_message_via_list"):
        return "Awaiting a reply: unclear, the last message came through a mailing list."
    if not any(not item.get("is_draft") for item in thread.get("messages") or []):
        return "Awaiting a reply: no, nothing has been sent in this conversation."
    return "Awaiting a reply: no, the mailbox owner wrote last."


def _reply_counts(threads: list[dict[str, Any]]) -> str:
    """Count reply states in code, so a small model does not have to (llama3.2:3b miscounted)."""
    states = [_reply_state(thread) for thread in threads]
    yes = sum(state.startswith("Awaiting a reply: yes") for state in states)
    unclear = sum(state.startswith("Awaiting a reply: unclear") for state in states)
    return (
        f"Of these, awaiting a reply: {yes}. Unclear, through a mailing list: {unclear}."
        f" Not awaiting a reply: {len(states) - yes - unclear}."
    )


def _needs_attention(thread: dict[str, Any]) -> bool:
    """Awaiting a reply, or unclear because it came through a mailing list."""
    return bool(thread.get("awaiting_reply")) or bool(thread.get("last_message_via_list"))


def _conversation(index: int, thread: dict[str, Any], *, brief: bool) -> list[str]:
    messages = thread.get("messages") or []
    shown = messages[-1:] if brief else messages[-MESSAGES_SHOWN:]
    hidden = len(messages) - len(shown) + int(thread.get("messages_omitted") or 0)
    lines = [
        "",
        f"Conversation {index}: {_flat(thread.get('subject')) or '(no subject)'}",
        f"  {thread.get('message_count', len(messages))} messages."
        f" Has unread: {_yes_no(thread.get('has_unread'))}. {_reply_state(thread)}",
    ]
    if hidden:
        lines.append(f"  {hidden} earlier messages not shown.")
    limit = BRIEF_CHARS if brief else SNIPPET_CHARS
    lines.extend(
        _message_line(hidden + 1 + offset, item, limit=limit) for offset, item in enumerate(shown)
    )
    return lines


def render_search(data: dict[str, Any]) -> str:
    """Render the dict built by the threads_search tool. Expects already-redacted data.

    Conversations that need attention come first and in full. The rest are brief, so the few
    that matter are not buried under automated mail.
    """
    threads = data.get("threads") or []
    lines = [f"Mailbox: {_flat(data.get('mailbox'))}. Conversations returned: {len(threads)}."]
    if data.get("query"):
        lines.append(f"Gmail search run: {_flat(data.get('query'))}")
    if data.get("dropped_terms"):
        terms = ", ".join(_flat(term) for term in data["dropped_terms"])
        lines.append(f"Left out because Gmail does not support them: {terms}")
    if threads:
        lines.append(_reply_counts(threads))
    if data.get("more_results_exist"):
        lines.append("More conversations match this search than are shown here.")
    waiting = [thread for thread in threads if thread.get("awaiting_reply")]
    unclear = [thread for thread in threads if _needs_attention(thread) and thread not in waiting]
    others = [thread for thread in threads if not _needs_attention(thread)]
    sections = (
        (waiting, "Section A. Awaiting a reply: someone else wrote last.", False),
        (unclear, "Section B. Unclear: the last message came through a mailing list.", False),
        (others, "Section C. Not awaiting a reply. Newest message only, shortened.", True),
    )
    index = 0
    for group, heading, brief in sections:
        if not group:
            continue
        lines.append("")
        lines.append(heading)
        for thread in group:
            index += 1
            lines.extend(_conversation(index, thread, brief=brief))
    if not threads:
        lines.append("No conversations matched this search.")
    return "\n".join(lines)


def _thread_limits(messages: list[dict[str, Any]]) -> list[int]:
    """Text allowed per message. Zero means the message is not shown.

    The newest messages get the most room, since a reply answers them. Older ones get a short
    snippet each until the budget runs out. The rest are counted, never silently dropped.
    """
    limits = [0] * len(messages)
    left = THREAD_BODY_BUDGET
    for position in reversed(range(len(messages))):
        recent = len(messages) - position <= THREAD_RECENT_MESSAGES
        wanted = THREAD_RECENT_CHARS if recent else THREAD_OLDER_CHARS
        if wanted > left:
            break
        limits[position] = wanted
        left -= wanted
    return limits


def render_thread(data: dict[str, Any]) -> str:
    """Render the dict built by the thread_get tool. Expects already-redacted data.

    Quoted earlier mail is cut from each body, since the earlier messages are shown themselves.
    """
    messages = data.get("messages") or []
    limits = _thread_limits(messages)
    first_shown = next((index for index, limit in enumerate(limits) if limit), len(messages))
    omitted = int(data.get("messages_omitted") or 0)
    hidden = omitted + first_shown
    lines = [
        f"Conversation: {_flat(data.get('subject')) or '(no subject)'}",
        f"{data.get('message_count', len(messages))} messages, oldest first."
        f" Has unread: {_yes_no(data.get('has_unread'))}. {_reply_state(data)}",
    ]
    if hidden:
        lines.append(f"{hidden} earlier messages not shown.")
    lines.extend(
        _message_line(omitted + index + 1, messages[index], limit=limits[index], unquote=True)
        for index in range(first_shown, len(messages))
    )
    if not messages:
        lines.append("This conversation has no messages.")
    return "\n".join(lines)
