"""EKO-4-03 K-04, unit half (gate 1 G-3 A, G-9 A; ADR-0002 *Polish text*; the ADR-0003 gate-2 rule
"Each text field of a request model has a raw-length cap applied before trimming and Unicode
normalisation"): a note's text is refused when empty, whitespace only, unstorable or over 10 000
characters of its stored form, and is otherwise stored trimmed and NFC with its inside unchanged.
The request model judges it on the body alone; the refusal names the field with a fixed reason
that repeats no value. The largest valid note body fits the build-time body bound.

The runtime half, on create and on edit through the API:
`tests/runtime/eko403/test_eko403_k04_note_text_refused_or_stored_unchanged.py`.
"""

import json
import unicodedata
from typing import Any

import pytest
from pydantic import ValidationError

import app.main as main
from app.api.notes import LARGEST_NOTE_BODY, NoteIn
from app.domain import notes as rules
from app.main import REQUEST_BODY_LIMIT

ASTRAL = "\U0001f33e"
LIMIT = 10_000
INSIDE = "Uwaga: <script>alert(1)</script> &amp; zażółć gęślą jaźń \U0001f33e\n\r\n\tkoniec  x"
NFD_A = unicodedata.normalize("NFD", "ą")


def refusal(raw: Any) -> list[dict[str, Any]]:
    with pytest.raises(ValidationError) as refused:
        NoteIn.model_validate(raw)
    return [dict(error) for error in refused.value.errors()]


@pytest.mark.parametrize(
    "raw",
    [
        {},
        {"text": None},
        {"text": ""},
        {"text": " "},
        {"text": "\t\t"},
        {"text": "\n\r\n"},
        {"text": " "},
        {"text": "　"},
        {"text": " \t\n 　 "},
        {"text": "x\x00y"},
        {"text": "x\ud800y"},
        {"text": "x" * (LIMIT + 1)},
        {"text": 5},
    ],
    ids=[
        "missing",
        "null",
        "empty",
        "space",
        "tabs",
        "newlines",
        "nbsp",
        "ideographic-space",
        "mixed-whitespace",
        "nul",
        "lone-surrogate",
        "10001",
        "not-a-string",
    ],
)
def test_k04_refused_texts_name_the_field_and_repeat_no_value(raw: dict[str, Any]) -> None:
    errors = refusal(raw)
    assert [e["loc"] for e in errors] == [("text",)]
    for error in errors:
        assert "input" not in str(error.get("msg", ""))
        value = raw.get("text")
        if isinstance(value, str) and value.strip():
            assert value not in str(error.get("msg", "")) + str(error.get("ctx", ""))


@pytest.mark.parametrize(
    ("raw", "stored"),
    [
        ("x", "x"),
        ("  x  ", "x"),
        ("　x ", "x"),
        ("x" * LIMIT, "x" * LIMIT),
        (INSIDE, INSIDE),
        (f"  {INSIDE}\n", INSIDE),
        (unicodedata.normalize("NFD", "Zażółć"), "Zażółć"),
        ("a   b", "a   b"),
    ],
    ids=["x", "padded", "unicode-padded", "10000", "inside-kept", "inside-padded", "nfd", "spaces"],
)
def test_k04_accepted_texts_are_stored_trimmed_and_nfc(raw: str, stored: str) -> None:
    assert NoteIn.model_validate({"text": raw}).text == stored
    assert rules.note_text(raw) == stored


def test_k04_contrast_one_character_apart_the_result_reverses() -> None:
    assert NoteIn.model_validate({"text": "x"}).text == "x"
    assert refusal({"text": " "})
    assert NoteIn.model_validate({"text": "x" * LIMIT}).text == "x" * LIMIT
    assert refusal({"text": "x" * (LIMIT + 1)})


def test_k04_edge_the_bound_is_counted_on_the_stored_nfc_form() -> None:
    raw = NFD_A * 6_000
    assert len(raw) == 12_000 > LIMIT
    assert NoteIn.model_validate({"text": raw}).text == "ą" * 6_000
    over = NFD_A * (LIMIT + 1)
    assert refusal({"text": over})


def test_k04_edge_a_text_over_the_raw_cap_is_refused_before_any_trimming() -> None:
    assert rules.NOTE_TEXT_RAW_LIMIT == 4 * LIMIT
    errors = refusal({"text": " " * (rules.NOTE_TEXT_RAW_LIMIT + 1)})
    assert [e["type"] for e in errors] == ["string_too_long"]


def test_k04_edge_the_largest_note_body_fits_the_bound_and_the_limit() -> None:
    body = json.dumps({"text": ASTRAL * rules.NOTE_TEXT_RAW_LIMIT}).encode("ascii")
    escaped_key = body.replace(b'"text"', b'"\\u0074\\u0065\\u0078\\u0074"')
    assert len(escaped_key) > 12 * rules.NOTE_TEXT_RAW_LIMIT
    assert len(escaped_key) <= LARGEST_NOTE_BODY <= REQUEST_BODY_LIMIT
    assert set(NoteIn.model_fields) == {"text"}


def test_k04_edge_the_app_refuses_to_build_with_a_limit_below_the_largest_note_body(
    backend_env: None, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    # The customer bound is larger; set aside so the note's own check is the one reached.
    monkeypatch.setattr(main, "LARGEST_CREATE_BODY", 0)
    monkeypatch.setattr(main, "REQUEST_BODY_LIMIT", LARGEST_NOTE_BODY - 1)
    with pytest.raises(SystemExit):
        main.create_app()
    refusals = [r.exc_info[1] for r in caplog.records if r.exc_info and r.exc_info[1]]
    assert [str(e) for e in refusals] == ["the request body limit refuses a valid note"]


def test_k04_edge_contrast_the_app_builds_with_the_limit_at_the_largest_note_body(
    backend_env: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(main, "LARGEST_CREATE_BODY", 0)
    monkeypatch.setattr(main, "REQUEST_BODY_LIMIT", LARGEST_NOTE_BODY)
    main.create_app()
