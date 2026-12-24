# github-reposummary — Repo Radar

Mistral Workflow that reports, for one GitHub repository and one date, **everything merged since that
date** and **every pull request still waiting for review**, each with a one-line summary and a link,
posted as a Slack digest.

## What one run does

1. Reads the requested repository through the `github_app` connector.
2. Collects merged pull requests (`merged_at >= since`, newest first) and all open pull requests.
3. Asks `mistral-medium-latest` for one line per pull request (batches of 10, JSON reply, fallback to
   the PR title when the model skips an item, answers with garbage, or exceeds 160 characters).
4. Composes a Slack message with sections *Scalone od …*, *Otwarte — czeka na recenzję*,
   *Otwarte — pozostałe*; long digests are split at 3800 characters and posted as thread replies.
5. Sends it through the `slack` connector and returns counts plus the message permalink.

A pull request "waits for review" when it is not a draft and either has requested reviewers or has no
`APPROVED` / `CHANGES_REQUESTED` review yet.

## Input

| Field | Type | Default | Meaning |
| --- | --- | --- | --- |
| `repo` | string | required | `owner/name`; a GitHub URL is accepted and normalised |
| `since` | string | required | `YYYY-MM-DD`, UTC; merged pull requests from that day on |
| `slack_channel` | string | `U0C1S3H4GK1` | Slack channel ID; a user ID sends a direct message |
| `merged_limit` | int | `60` | cap on merged pull requests (1–200) |
| `open_limit` | int | `60` | cap on open pull requests (1–200) |
| `summary_language` | string | `pl` | language of the one-line summaries |

Example input:

```json
{"repo": "mistralai/mistral-common", "since": "2026-02-01"}
```

## Identity and credentials

The workflow is declared `on_behalf_of=True`, so it runs with the credentials of the user who starts
it. That requires:

- a **hardened** managed deployment (on-by-default for deployments created in Studio; pass
  `hardened=true` when deploying through the API);
- a valid **`github_app`** credential of the triggering user (OAuth2) with read access to the target
  repository;
- a valid **`slack`** credential of the triggering user (OAuth2) that can post to the target
  conversation.

No secrets are needed: the worker authenticates with the service-account token the platform injects.

## Local development

```bash
uv sync --frozen --extra dev
uv run pytest -q
uv run ruff check . && uv run ruff format --check .
```

Run the worker against a scratch deployment name so it cannot take production executions:

```bash
MISTRAL_API_KEY=... DEPLOYMENT_NAME=repo-radar-local uv run python -m entrypoints.worker
```

Start an execution from another shell:

```bash
curl -X POST "$MISTRAL_SERVER_URL/v1/workflows/repo-radar/execute" \
  -H "Authorization: Bearer $MISTRAL_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{"input": {"repo": "bmateuszideas/github-reposummary", "since": "2026-02-01"}, "wait_for_result": true}'
```

## Deployment (Mistral Cloud, managed)

- Source: this repository, build directory `.`, Dockerfile `Dockerfile` at the root.
- Deployment name: `repo-radar`, created hardened.
- The image starts the worker with `CMD ["/app/.venv/bin/python", "-m", "entrypoints.worker"]`; the
  worker registers the `repo-radar` workflow automatically on boot.
- Requires the Mistral GitHub App installed on this repository and a workspace plan that allows
  managed deployments.

## Layout

```text
entrypoints/worker.py            worker bootstrap, discovers workflows in `workflows`
workflows/repo_radar/models.py   input/output models and validation
workflows/repo_radar/github.py   repository parsing, payload unwrapping, review rules
workflows/repo_radar/activities.py  GitHub reads, model summaries, Slack post
workflows/repo_radar/message.py  digest composition and splitting
workflows/repo_radar/workflow.py orchestration (`repo-radar`, OBO)
tests/                           unit tests for every rule above
```
