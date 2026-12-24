from __future__ import annotations

import json
import re
from typing import Any

SUMMARY_MAX_CHARS = 160
BATCH_SIZE = 10
MAX_RAW_CHARS = 240

_FENCE = re.compile(r"^```(?:json)?\s*|\s*```$", re.MULTILINE)
_PREFIX = re.compile(r"^\s*(?:[-*•]|\d+[.)])\s+")
_NUMBER_PREFIX = re.compile(r"^\s*#?\d+\s*[—:-]\s*")

LANGUAGE_NAMES = {"pl": "Polish", "en": "English", "de": "German", "fr": "French", "es": "Spanish"}


def build_prompt(pulls: list[dict[str, Any]], language: str) -> str:
    target = LANGUAGE_NAMES.get(language, language)
    payload = [
        {
            "number": pull["number"],
            "title": pull["title"],
            "body": (pull.get("body") or "")[:700],
            "files_changed": pull.get("changed_files", 0),
            "additions": pull.get("additions", 0),
            "deletions": pull.get("deletions", 0),
            "state": "merged" if pull.get("merged") else "open",
        }
        for pull in pulls
    ]
    return (
        "You summarise GitHub pull requests for a reviewer who reads them in a single Slack digest.\n"
        f"For every item below write exactly one line in {target}, at most 140 characters, saying what "
        "actually changed in concrete terms (which behaviour, module or file area, and what it becomes).\n"
        "Rules: no greeting, no markdown, no bullet characters, no PR number, no author, no speculation. "
        "Use only the title, body and diff statistics given; when they are too thin, restate the title's "
        "change without inventing facts.\n"
        "Reply with a JSON object only, mapping each pull request number as a string to its line, e.g. "
        '{"12": "Dodaje walidację daty wejściowej i testy dla niej"}.\n\n'
        f"Items:\n{json.dumps(payload, ensure_ascii=False)}"
    )


def batches(pulls: list[dict[str, Any]], size: int = BATCH_SIZE) -> list[list[dict[str, Any]]]:
    return [pulls[index : index + size] for index in range(0, len(pulls), size)]


def clean_summary(text: str) -> str | None:
    candidate = str(text or "").strip()
    candidate = _FENCE.sub("", candidate).strip()
    candidate = _PREFIX.sub("", candidate)
    candidate = _NUMBER_PREFIX.sub("", candidate)
    candidate = " ".join(candidate.split())
    if not candidate:
        return None
    if len(candidate) > MAX_RAW_CHARS:
        return None
    return candidate[:SUMMARY_MAX_CHARS]


def files_label(count: int) -> str:
    if count == 1:
        return "1 plik"
    if 2 <= count % 10 <= 4 and not 12 <= count % 100 <= 14:
        return f"{count} pliki"
    return f"{count} plików"


def fallback_summary(pull: dict[str, Any]) -> str:
    title = " ".join(str(pull.get("title") or "").split())
    if not title:
        return "Bez tytułu w opisie zmiany."
    changed = int(pull.get("changed_files") or 0)
    suffix = f" ({files_label(changed)})" if changed else ""
    return (title[: SUMMARY_MAX_CHARS - len(suffix)] + suffix).strip()


def parse_summaries(raw: str, allowed_numbers: set[int]) -> dict[int, str]:
    text = str(raw or "").strip()
    text = _FENCE.sub("", text).strip()
    start = text.find("{")
    end = text.rfind("}")
    if start == -1 or end == -1 or end <= start:
        return {}
    try:
        parsed = json.loads(text[start : end + 1])
    except ValueError:
        return {}
    if not isinstance(parsed, dict):
        return {}
    summaries: dict[int, str] = {}
    for key, value in parsed.items():
        try:
            number = int(str(key).strip().lstrip("#"))
        except ValueError:
            continue
        if number not in allowed_numbers:
            continue
        cleaned = clean_summary(value)
        if cleaned:
            summaries[number] = cleaned
    return summaries


def apply_summaries(pulls: list[dict[str, Any]], summaries: dict[int, str]) -> list[dict[str, Any]]:
    resolved: dict[int, str] = {}
    for key, value in (summaries or {}).items():
        try:
            resolved[int(str(key).strip().lstrip("#"))] = value
        except (TypeError, ValueError):
            continue
    enriched: list[dict[str, Any]] = []
    for pull in pulls:
        entry = dict(pull)
        candidate = resolved.get(int(pull.get("number") or 0))
        entry["summary"] = clean_summary(candidate) if candidate else None
        if not entry["summary"]:
            entry["summary"] = fallback_summary(pull)
        enriched.append(entry)
    return enriched
