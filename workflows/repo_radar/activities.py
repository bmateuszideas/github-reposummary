from __future__ import annotations

import asyncio
from datetime import timedelta
from typing import Any

import mistralai.workflows as workflows
from mistralai.workflows import Depends
from mistralai.workflows.client import get_mistral_client
from mistralai.workflows.core.auth import RunAs
from mistralai.workflows.plugins.mistralai.connectors import ConnectorClient, connector

from .github import (
    MERGED_FIELDS,
    OPEN_FIELDS,
    awaiting_review,
    merged_since,
    normalise_pull,
    page_is_older_than,
    parse_date,
    parse_repo,
    review_states,
    tool_items,
    tool_value,
)
from .summarize import batches, build_prompt, fallback_summary, parse_summaries

github_connector = connector("github_app")
slack_connector = connector("slack")

SUMMARY_MODEL = "mistral-medium-latest"
PAGE_SIZE = 50
MAX_PAGES = 12
REVIEW_CONCURRENCY = 5


def _first_ts(payload: Any) -> str | None:
    if isinstance(payload, dict):
        candidate = payload.get("ts")
        if isinstance(candidate, str) and candidate:
            return candidate
        for value in payload.values():
            found = _first_ts(value)
            if found:
                return found
    elif isinstance(payload, list):
        for value in payload:
            found = _first_ts(value)
            if found:
                return found
    return None


def _permalink(payload: Any) -> str | None:
    value = tool_value(payload)
    if isinstance(value, dict):
        for key in ("message_link", "permalink", "url"):
            candidate = value.get(key)
            if isinstance(candidate, str) and candidate:
                return candidate
    return None


@workflows.activity(name="fetch-merged-pulls", start_to_close_timeout=timedelta(minutes=5))
async def fetch_merged_pulls(
    repo: str,
    since: str,
    limit: int,
    github: ConnectorClient = Depends(github_connector),
) -> dict[str, Any]:
    owner, name = parse_repo(repo)
    since_date = parse_date(since)
    collected: list[dict[str, Any]] = []
    page = 1

    while page <= MAX_PAGES:
        payload = await github.call_tool(
            tool_name="list_pull_requests",
            arguments={
                "owner": owner,
                "repo": name,
                "state": "closed",
                "sort": "updated",
                "direction": "desc",
                "page": page,
                "perPage": PAGE_SIZE,
                "fields": MERGED_FIELDS,
            },
        )
        items = [normalise_pull(item) for item in tool_items(payload)]
        if not items:
            break
        collected.extend(pull for pull in items if merged_since(pull, since_date))
        if page_is_older_than(items, since_date):
            break
        page += 1

    collected.sort(key=lambda pull: str(pull.get("merged_at") or ""), reverse=True)
    truncated = len(collected) > limit
    return {"pulls": collected[:limit], "truncated": truncated}


@workflows.activity(name="fetch-open-pulls", start_to_close_timeout=timedelta(minutes=8))
async def fetch_open_pulls(
    repo: str,
    limit: int,
    github: ConnectorClient = Depends(github_connector),
) -> dict[str, Any]:
    owner, name = parse_repo(repo)
    pulls: list[dict[str, Any]] = []
    page = 1

    while len(pulls) < limit and page <= MAX_PAGES:
        payload = await github.call_tool(
            tool_name="list_pull_requests",
            arguments={
                "owner": owner,
                "repo": name,
                "state": "open",
                "sort": "updated",
                "direction": "desc",
                "page": page,
                "perPage": PAGE_SIZE,
                "fields": OPEN_FIELDS,
            },
        )
        items = [normalise_pull(item) for item in tool_items(payload)]
        if not items:
            break
        pulls.extend(items)
        page += 1

    truncated = len(pulls) > limit
    pulls = pulls[:limit]

    semaphore = asyncio.Semaphore(REVIEW_CONCURRENCY)

    async def submitted_states(pull: dict[str, Any]) -> list[str]:
        async with semaphore:
            response = await github.call_tool(
                tool_name="pull_request_read",
                arguments={
                    "method": "get_reviews",
                    "owner": owner,
                    "repo": name,
                    "pullNumber": pull["number"],
                },
            )
            return review_states(tool_items(response))

    pending = [pull for pull in pulls if not pull.get("draft")]
    results = await asyncio.gather(*(submitted_states(pull) for pull in pending), return_exceptions=True)
    states: dict[int, list[str]] = {pull["number"]: [] for pull in pulls if pull.get("draft")}
    for pull, result in zip(pending, results, strict=True):
        states[pull["number"]] = [] if isinstance(result, BaseException) else list(result)

    for pull in pulls:
        pull["waiting"] = awaiting_review(pull, states.get(pull["number"], []))

    return {"pulls": pulls, "truncated": truncated}


@workflows.activity(name="summarise-pulls", start_to_close_timeout=timedelta(minutes=6))
async def summarize_pulls(
    pulls: list[dict[str, Any]],
    language: str = "pl",
) -> dict[str, Any]:
    if not pulls:
        return {"summaries": {}}

    client = get_mistral_client(run_as=RunAs.DEPLOYMENT)
    generated: dict[int, str] = {}

    for batch in batches(pulls):
        numbers = {int(pull["number"]) for pull in batch}
        try:
            response = await client.chat.complete_async(
                model=SUMMARY_MODEL,
                messages=[{"role": "user", "content": build_prompt(batch, language)}],
                temperature=0.1,
            )
            content = response.choices[0].message.content or ""
            generated.update(parse_summaries(content, numbers))
        except Exception:
            continue

    resolved: dict[int, str] = {}
    for pull in pulls:
        number = int(pull["number"])
        resolved[number] = generated.get(number) or fallback_summary(pull)
    return {"summaries": {str(number): line for number, line in resolved.items()}}


@workflows.activity(name="post-digest-to-slack", start_to_close_timeout=timedelta(minutes=3))
async def post_digest_to_slack(
    channel: str,
    messages: list[str],
    slack: ConnectorClient = Depends(slack_connector),
) -> dict[str, Any]:
    if not messages:
        return {"posted": 0, "thread_ts": None, "permalink": None}

    first = await slack.call_tool(
        tool_name="slack_send_message",
        arguments={"channel_id": channel, "message": messages[0]},
    )
    thread_ts = _first_ts(tool_value(first))
    permalink = _permalink(first)

    posted = 1
    for message in messages[1:]:
        arguments: dict[str, Any] = {"channel_id": channel, "message": message}
        if thread_ts:
            arguments["thread_ts"] = thread_ts
        await slack.call_tool(tool_name="slack_send_message", arguments=arguments)
        posted += 1

    return {"posted": posted, "thread_ts": thread_ts, "permalink": permalink}
