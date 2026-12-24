from __future__ import annotations

from datetime import date

import pydantic

from .github import parse_date, parse_repo

DEFAULT_SLACK_CHANNEL = "U0C1S3H4GK1"
DEFAULT_SUMMARY_LANGUAGE = "pl"
MAX_ITEMS = 200


class RepoRadarInput(pydantic.BaseModel):
    repo: str = pydantic.Field(description="Repository handle, owner/name, e.g. mistralai/mistral-common")
    since: str = pydantic.Field(description="Date (YYYY-MM-DD, UTC) from which merged pull requests count")
    slack_channel: str = pydantic.Field(
        default=DEFAULT_SLACK_CHANNEL,
        description="Slack channel ID, or a user ID for a direct message",
    )
    merged_limit: int = pydantic.Field(default=60, ge=1, le=MAX_ITEMS)
    open_limit: int = pydantic.Field(default=60, ge=1, le=MAX_ITEMS)
    summary_language: str = pydantic.Field(default=DEFAULT_SUMMARY_LANGUAGE, min_length=2, max_length=8)

    @pydantic.field_validator("repo")
    @classmethod
    def _check_repo(cls, value: str) -> str:
        owner, name = parse_repo(value)
        return f"{owner}/{name}"

    @pydantic.field_validator("since")
    @classmethod
    def _check_since(cls, value: str) -> str:
        return parse_date(value).isoformat()

    def since_date(self) -> date:
        return parse_date(self.since)


class RepoRadarOutput(pydantic.BaseModel):
    repo: str
    since: str
    merged_count: int
    open_count: int
    waiting_count: int
    merged_truncated: bool
    open_truncated: bool
    messages_posted: int
    slack_channel: str
    message_permalink: str | None = None
