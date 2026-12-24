import pydantic
import pytest

from workflows.repo_radar.models import RepoRadarInput


def test_input_normalises_handle_and_date():
    request = RepoRadarInput(repo="https://github.com/o/r.git", since="2026-02-01")
    assert request.repo == "o/r"
    assert request.since == "2026-02-01"
    assert request.slack_channel == "U0C1S3H4GK1"
    assert request.since_date().isoformat() == "2026-02-01"


def test_input_rejects_bad_handle_and_date():
    with pytest.raises(pydantic.ValidationError):
        RepoRadarInput(repo="not-a-repo", since="2026-02-01")
    with pytest.raises(pydantic.ValidationError):
        RepoRadarInput(repo="o/r", since="01.02.2026")


def test_input_bounds_limits():
    with pytest.raises(pydantic.ValidationError):
        RepoRadarInput(repo="o/r", since="2026-02-01", merged_limit=0)
