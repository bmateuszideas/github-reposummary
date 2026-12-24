from __future__ import annotations

from typing import Any

SLACK_MESSAGE_LIMIT = 3800
EMPTY = "— brak"


def _day(value: str | None) -> str:
    text = str(value or "")
    return text[:10] if len(text) >= 10 else "?"


def format_merged_line(pull: dict[str, Any]) -> str:
    title = pull.get("title") or "(bez tytułu)"
    url = pull.get("url") or ""
    link = f"<{url}|#{pull.get('number')} {title}>" if url else f"#{pull.get('number')} {title}"
    return f"• {link} — {pull.get('summary') or ''} — @{pull.get('author')} · scalone {_day(pull.get('merged_at'))}"


def format_open_line(pull: dict[str, Any]) -> str:
    title = pull.get("title") or "(bez tytułu)"
    url = pull.get("url") or ""
    link = f"<{url}|#{pull.get('number')} {title}>" if url else f"#{pull.get('number')} {title}"
    parts = [f"• {link} — {pull.get('summary') or ''} — @{pull.get('author')}"]
    if pull.get("draft"):
        parts.append("· draft")
    elif pull.get("waiting"):
        reviewers = pull.get("requested_reviewers") or []
        if reviewers:
            parts.append("· czeka na recenzję: " + ", ".join(f"@{name}" for name in reviewers))
        else:
            parts.append("· czeka na recenzję: bez recenzji")
    return " ".join(parts)


def _split_section(heading: str, lines: list[str], limit: int) -> list[str]:
    if not lines:
        return [f"{heading}\n{EMPTY}"]
    blocks: list[str] = []
    current = heading
    for line in lines:
        candidate = f"{current}\n{line}"
        if len(candidate) > limit:
            blocks.append(current)
            current = f"{heading} (cd.)\n{line}"
        else:
            current = candidate
    blocks.append(current)
    return blocks


def compose_messages(
    repo: str,
    since: str,
    merged: list[dict[str, Any]],
    waiting: list[dict[str, Any]],
    others: list[dict[str, Any]],
    merged_truncated: bool = False,
    open_truncated: bool = False,
    limit: int = SLACK_MESSAGE_LIMIT,
) -> list[str]:
    notes: list[str] = []
    if merged_truncated:
        notes.append(f"lista scalonych ucięta do {len(merged)}")
    if open_truncated:
        notes.append(f"lista otwartych ucięta do {len(waiting) + len(others)}")

    header = (
        f"*Repo Radar* · `{repo}` · od `{since}`\n"
        f"Scalone: *{len(merged)}* · Otwarte: *{len(waiting) + len(others)}* · "
        f"Czeka na recenzję: *{len(waiting)}*"
    )
    if notes:
        header = header + "\n_" + "; ".join(notes) + "_"

    blocks = [header]
    blocks.extend(
        _split_section(f"*Scalone od {since} ({len(merged)})*", [format_merged_line(p) for p in merged], limit)
    )
    blocks.extend(
        _split_section(
            f"*Otwarte — czeka na recenzję ({len(waiting)})*",
            [format_open_line(p) for p in waiting],
            limit,
        )
    )
    if others:
        blocks.extend(
            _split_section(
                f"*Otwarte — pozostałe ({len(others)})*",
                [format_open_line(p) for p in others],
                limit,
            )
        )

    messages: list[str] = []
    current = ""
    for block in blocks:
        candidate = f"{current}\n\n{block}" if current else block
        if len(candidate) > limit and current:
            messages.append(current)
            current = block
        else:
            current = candidate
    if current:
        messages.append(current)
    return messages
