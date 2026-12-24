from workflows.repo_radar.message import SLACK_MESSAGE_LIMIT, compose_messages

MERGED = [
    {
        "number": 12,
        "title": "Dodaje walidację daty",
        "url": "https://github.com/o/r/pull/12",
        "author": "anna",
        "merged_at": "2026-02-02T12:00:00Z",
        "summary": "Waliduje format wejściowej daty i odrzuca błędne wartości",
    }
]

WAITING = [
    {
        "number": 34,
        "title": "Refaktor klienta",
        "url": "https://github.com/o/r/pull/34",
        "author": "piotr",
        "waiting": True,
        "requested_reviewers": ["anna", "marek"],
        "summary": "Wydziela warstwę HTTP z klasy klienta",
    }
]

OTHERS = [
    {
        "number": 56,
        "title": "Podbija zależność",
        "url": "https://github.com/o/r/pull/56",
        "author": "ola",
        "draft": True,
        "waiting": False,
        "summary": "Aktualizuje bibliotekę do wersji 4.2",
    }
]


def test_compose_reports_counts_and_links():
    messages = compose_messages("o/r", "2026-02-01", MERGED, WAITING, OTHERS)
    assert len(messages) == 1
    body = messages[0]
    assert "*Repo Radar* · `o/r` · od `2026-02-01`" in body
    assert "Scalone: *1*" in body
    assert "Czeka na recenzję: *1*" in body
    assert "<https://github.com/o/r/pull/12|#12 Dodaje walidację daty>" in body
    assert "scalone 2026-02-02" in body
    assert "czeka na recenzję: @anna, @marek" in body
    assert "· draft" in body


def test_compose_marks_empty_merged_section():
    messages = compose_messages("o/r", "2026-02-01", [], [], [])
    body = messages[0]
    assert "*Scalone od 2026-02-01 (0)*\n— brak" in body
    assert "*Otwarte — pozostałe" not in body


def test_compose_notes_truncation():
    body = compose_messages("o/r", "2026-02-01", MERGED, WAITING, OTHERS, True, True)[0]
    assert "lista scalonych ucięta do 1" in body
    assert "lista otwartych ucięta do 2" in body


def test_compose_splits_long_digests_under_the_limit():
    merged = [
        {
            "number": number,
            "title": "Tytuł " + str(number),
            "url": f"https://github.com/o/r/pull/{number}",
            "author": "anna",
            "merged_at": "2026-02-02T12:00:00Z",
            "summary": "Opis zmiany " * 8,
        }
        for number in range(1, 61)
    ]
    messages = compose_messages("o/r", "2026-02-01", merged, [], [])
    assert len(messages) > 1
    assert all(len(message) <= SLACK_MESSAGE_LIMIT for message in messages)
    assert messages[0].startswith("*Repo Radar*")
    assert "(cd.)" in "".join(messages)
