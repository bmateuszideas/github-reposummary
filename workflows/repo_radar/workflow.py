from __future__ import annotations

import mistralai.workflows as workflows
from mistralai.workflows.plugins.mistralai.connectors import uses_connectors

from .activities import (
    fetch_merged_pulls,
    fetch_open_pulls,
    github_connector,
    post_digest_to_slack,
    slack_connector,
    summarize_pulls,
)
from .message import compose_messages
from .models import RepoRadarInput, RepoRadarOutput
from .summarize import apply_summaries


@workflows.workflow.define(name="repo-radar", on_behalf_of=True)
@uses_connectors(github_connector, slack_connector)
class RepoRadarWorkflow:
    @workflows.workflow.entrypoint
    async def run(self, request: RepoRadarInput) -> RepoRadarOutput:
        merged = await fetch_merged_pulls(request.repo, request.since, request.merged_limit)
        open_pulls = await fetch_open_pulls(request.repo, request.open_limit)

        merged_pulls = merged["pulls"]
        open_list = open_pulls["pulls"]
        waiting = [pull for pull in open_list if pull.get("waiting")]
        others = [pull for pull in open_list if not pull.get("waiting")]

        summaries = await summarize_pulls(merged_pulls + open_list, request.summary_language)
        merged_pulls = apply_summaries(merged_pulls, summaries["summaries"])
        waiting = apply_summaries(waiting, summaries["summaries"])
        others = apply_summaries(others, summaries["summaries"])

        messages = compose_messages(
            repo=request.repo,
            since=request.since,
            merged=merged_pulls,
            waiting=waiting,
            others=others,
            merged_truncated=bool(merged["truncated"]),
            open_truncated=bool(open_pulls["truncated"]),
        )
        posted = await post_digest_to_slack(request.slack_channel, messages)

        return RepoRadarOutput(
            repo=request.repo,
            since=request.since,
            merged_count=len(merged_pulls),
            open_count=len(open_list),
            waiting_count=len(waiting),
            merged_truncated=bool(merged["truncated"]),
            open_truncated=bool(open_pulls["truncated"]),
            messages_posted=int(posted["posted"]),
            slack_channel=request.slack_channel,
            message_permalink=posted.get("permalink"),
        )
