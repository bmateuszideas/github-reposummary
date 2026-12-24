from workflows.repo_radar.summarize import (
    apply_summaries,
    build_prompt,
    clean_summary,
    fallback_summary,
    files_label,
    parse_summaries,
)

PULL = {
    "number": 12,
    "title": "Dodaje walidację daty",
    "body": "Sprawdza format YYYY-MM-DD",
    "changed_files": 3,
    "additions": 40,
    "deletions": 2,
    "merged": True,
}


def test_build_prompt_contains_items_and_language():
    prompt = build_prompt([PULL], "pl")
    assert "Polish" in prompt
    assert '"number": 12' in prompt
    assert "JSON object only" in prompt


def test_parse_summaries_accepts_fenced_json_and_ignores_unknown_numbers():
    raw = '```json\n{"12": "- Waliduje format daty wejściowej", "99": "obcy PR"}\n```'
    assert parse_summaries(raw, {12}) == {12: "Waliduje format daty wejściowej"}


def test_parse_summaries_returns_empty_on_garbage():
    assert parse_summaries("nie mam pojęcia", {12}) == {}
    assert parse_summaries('{"12": "' + "x" * 500 + '"}', {12}) == {}


def test_clean_summary_strips_prefixes_and_collapses_space():
    assert clean_summary("  -  #12 — Dodaje   testy ") == "Dodaje testy"
    assert clean_summary("   ") is None


def test_apply_summaries_falls_back_to_title():
    enriched = apply_summaries([PULL], {})
    assert enriched[0]["summary"].startswith("Dodaje walidację daty")
    assert "(3 pliki)" in enriched[0]["summary"]


def test_files_label_uses_polish_plurals():
    assert files_label(1) == "1 plik"
    assert files_label(3) == "3 pliki"
    assert files_label(5) == "5 plików"
    assert files_label(12) == "12 plików"
    assert files_label(22) == "22 pliki"


def test_apply_summaries_uses_model_output_when_present():
    enriched = apply_summaries([PULL], {"12": "Waliduje datę wejściową"})
    assert enriched[0]["summary"] == "Waliduje datę wejściową"


def test_fallback_summary_handles_missing_title():
    assert fallback_summary({"title": ""}) == "Bez tytułu w opisie zmiany."
