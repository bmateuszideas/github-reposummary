from datetime import date

import pytest

from workflows.repo_radar.github import (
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


def test_parse_repo_accepts_handle_and_url():
    assert parse_repo("mistralai/mistral-common") == ("mistralai", "mistral-common")
    assert parse_repo("https://github.com/bmateuszideas/github-reposummary") == (
        "bmateuszideas",
        "github-reposummary",
    )
    assert parse_repo(" bmateuszideas/github-reposummary.git ") == (
        "bmateuszideas",
        "github-reposummary",
    )


@pytest.mark.parametrize("value", ["", "no-slash", "a/b/c", "owner/", "/repo", "owner/re po"])
def test_parse_repo_rejects_malformed(value):
    with pytest.raises(ValueError):
        parse_repo(value)


def test_parse_date_requires_iso_day():
    assert parse_date("2026-01-31") == date(2026, 1, 31)
    with pytest.raises(ValueError):
        parse_date("31.01.2026")


def test_merged_since_uses_merged_at_and_flag():
    merged = {"merged": True, "merged_at": "2026-02-01T10:00:00Z"}
    assert merged_since(merged, date(2026, 2, 1))
    assert not merged_since(merged, date(2026, 2, 2))
    assert not merged_since({"merged": False, "merged_at": None}, date(2020, 1, 1))


def test_awaiting_review_rules():
    assert awaiting_review({"draft": False, "requested_reviewers": ["anna"]}, [])
    assert awaiting_review({"draft": False, "requested_reviewers": []}, [])
    assert not awaiting_review({"draft": True, "requested_reviewers": ["anna"]}, [])
    assert not awaiting_review({"draft": False, "requested_reviewers": []}, ["APPROVED"])
    assert not awaiting_review({"draft": False, "requested_reviewers": []}, ["changes_requested"])


def test_page_is_older_than_detects_pages_below_window():
    pulls = [{"updated_at": "2026-01-05T00:00:00Z"}, {"updated_at": "2026-01-01T00:00:00Z"}]
    assert page_is_older_than(pulls, date(2026, 1, 2))
    assert not page_is_older_than(pulls, date(2026, 1, 1))


def test_tool_items_unwraps_connector_payloads():
    assert tool_items({"result": [{"number": 1}]}) == [{"number": 1}]
    assert tool_items([{"type": "text", "text": '[{"number": 2}]'}]) == [{"number": 2}]
    assert tool_items({"content": [{"type": "text", "text": '{"number": 3}'}]}) == [{"number": 3}]
    assert tool_items(None) == []


def test_tool_value_unwraps_scalar_results():
    assert tool_value({"result": {"ok": True}}) == {"ok": True}
    assert tool_value({"content": [{"type": "text", "text": '{"ts": "1.2"}'}]}) == {"ts": "1.2"}


def test_normalise_pull_flattens_fields():
    pull = normalise_pull(
        {
            "number": 7,
            "title": "Fix login",
            "body": "x" * 5000,
            "html_url": "https://github.com/o/r/pull/7",
            "user": {"login": "anna"},
            "labels": ["bug"],
            "requested_reviewers": [{"login": "piotr"}],
            "additions": 3,
            "deletions": 1,
            "changed_files": 2,
            "merged": True,
            "merged_at": "2026-02-03T00:00:00Z",
            "merged_by": {"login": "marek"},
            "created_at": "2026-02-01T00:00:00Z",
            "updated_at": "2026-02-03T00:00:00Z",
        }
    )
    assert pull["number"] == 7
    assert pull["author"] == "anna"
    assert pull["merged_by"] == "marek"
    assert pull["requested_reviewers"] == ["piotr"]
    assert pull["labels"] == ["bug"]
    assert len(pull["body"]) == 1500


def test_review_states_reads_submitted_review_states():
    assert review_states([{"state": "APPROVED"}, {"state": "COMMENTED"}, "junk"]) == [
        "APPROVED",
        "COMMENTED",
    ]
