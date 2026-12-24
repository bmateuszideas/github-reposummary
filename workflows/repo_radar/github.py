from __future__ import annotations

import json
import re
from datetime import UTC, date, datetime
from typing import Any

REPO_PATTERN = re.compile(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$")
DATE_PATTERN = re.compile(r"^\d{4}-\d{2}-\d{2}$")
BODY_LIMIT = 1500

MERGED_FIELDS = [
    "number",
    "title",
    "body",
    "draft",
    "merged",
    "html_url",
    "user",
    "labels",
    "requested_reviewers",
    "merged_by",
    "additions",
    "deletions",
    "changed_files",
    "created_at",
    "updated_at",
    "closed_at",
    "merged_at",
]

OPEN_FIELDS = [
    "number",
    "title",
    "body",
    "draft",
    "html_url",
    "user",
    "labels",
    "requested_reviewers",
    "additions",
    "deletions",
    "changed_files",
    "created_at",
    "updated_at",
]


def parse_repo(value: str) -> tuple[str, str]:
    text = (value or "").strip()
    for prefix in ("https://github.com/", "http://github.com/", "git@github.com:"):
        if text.startswith(prefix):
            text = text[len(prefix) :]
    text = text.strip("/")
    if text.endswith(".git"):
        text = text[: -len(".git")]
    if not REPO_PATTERN.match(text):
        raise ValueError(f"repository handle must look like owner/name, got {value!r}")
    owner, name = text.split("/", 1)
    return owner, name


def parse_date(value: str) -> date:
    text = (value or "").strip()
    if not DATE_PATTERN.match(text):
        raise ValueError(f"date must be YYYY-MM-DD, got {value!r}")
    return date.fromisoformat(text)


def parse_timestamp(value: str | None) -> datetime | None:
    if not value:
        return None
    text = str(value).strip()
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    try:
        parsed = datetime.fromisoformat(text)
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=UTC)
    return parsed.astimezone(UTC)


def _json_or_text(text: str) -> Any:
    try:
        return json.loads(text)
    except (TypeError, ValueError):
        return text


def _content_texts(entries: Any) -> list[Any] | None:
    if not isinstance(entries, list) or not entries:
        return None
    if not all(isinstance(entry, dict) and "type" in entry for entry in entries):
        return None
    texts = [_json_or_text(entry.get("text", "")) for entry in entries if entry.get("type") == "text"]
    return texts or None


def tool_value(payload: Any) -> Any:
    if isinstance(payload, dict):
        for key in ("result", "structuredContent", "data"):
            if key in payload:
                return tool_value(payload[key])
        texts = _content_texts(payload.get("content"))
        if texts:
            return texts[0] if len(texts) == 1 else texts
    else:
        texts = _content_texts(payload)
        if texts:
            return texts[0] if len(texts) == 1 else texts
    return payload


def tool_items(payload: Any) -> list[dict[str, Any]]:
    value = tool_value(payload)
    if value is None:
        return []
    if isinstance(value, list):
        items: list[dict[str, Any]] = []
        for entry in value:
            if isinstance(entry, dict):
                items.append(entry)
        return items
    if isinstance(value, dict):
        for key in ("items", "pull_requests", "values", "reviews"):
            candidate = value.get(key)
            if isinstance(candidate, list):
                return [entry for entry in candidate if isinstance(entry, dict)]
        return [value]
    return []


def _login(value: Any) -> str | None:
    if isinstance(value, dict):
        login = value.get("login") or value.get("name")
        return str(login) if login else None
    if isinstance(value, str) and value.strip():
        return value.strip()
    return None


def normalise_pull(pull: dict[str, Any]) -> dict[str, Any]:
    body = pull.get("body") or ""
    labels = pull.get("labels") or []
    reviewers = pull.get("requested_reviewers") or []
    return {
        "number": int(pull.get("number") or 0),
        "title": str(pull.get("title") or "").strip(),
        "body": str(body)[:BODY_LIMIT],
        "url": str(pull.get("html_url") or ""),
        "author": _login(pull.get("user")) or "unknown",
        "draft": bool(pull.get("draft")),
        "merged": bool(pull.get("merged")),
        "merged_at": pull.get("merged_at"),
        "merged_by": _login(pull.get("merged_by")),
        "additions": int(pull.get("additions") or 0),
        "deletions": int(pull.get("deletions") or 0),
        "changed_files": int(pull.get("changed_files") or 0),
        "labels": [str(item) for item in labels if isinstance(item, str)],
        "requested_reviewers": [name for name in (_login(item) for item in reviewers) if name],
        "created_at": pull.get("created_at"),
        "updated_at": pull.get("updated_at"),
    }


def merged_since(pull: dict[str, Any], since: date | datetime) -> bool:
    merged_at = parse_timestamp(pull.get("merged_at"))
    if merged_at is None or not pull.get("merged"):
        return False
    threshold = since if isinstance(since, datetime) else datetime.combine(since, datetime.min.time(), UTC)
    return merged_at >= threshold


def awaiting_review(pull: dict[str, Any], submitted_reviews: list[str]) -> bool:
    if pull.get("draft"):
        return False
    if pull.get("requested_reviewers"):
        return True
    decided = {state.upper() for state in submitted_reviews}
    return not ({"APPROVED", "CHANGES_REQUESTED"} & decided)


def page_is_older_than(pulls: list[dict[str, Any]], since: date) -> bool:
    threshold = datetime.combine(since, datetime.min.time(), UTC)
    stamps = [parse_timestamp(pull.get("updated_at")) for pull in pulls]
    known = [stamp for stamp in stamps if stamp is not None]
    if not known:
        return True
    return min(known) < threshold


def review_states(reviews: list[dict[str, Any]]) -> list[str]:
    return [str(review.get("state") or "") for review in reviews if isinstance(review, dict)]
