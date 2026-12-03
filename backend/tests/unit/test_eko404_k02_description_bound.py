"""EKO-4-04 K-02, unit half (gate 1 G-2 A, G-7 A, G-10 A; ADR-0002 *Polish text* and *Now, today*;
ADR-0001 Constraint 3; the ADR-0003 gate-2 rule "Each text field of a request model has a raw-length
cap applied before trimming and Unicode normalisation"): an action's description is refused when
missing, empty, whitespace only, unstorable or over 1 000 characters of its stored form, and is
otherwise stored trimmed and NFC with its inside unchanged; a due date is a Europe/Warsaw calendar
day written exactly `YYYY-MM-DD`, or none. Both are judged by the request model on the body alone,
on create and on edit; a refusal names its field with a fixed reason that repeats no value. The
largest valid action body fits the build-time body bound.

The runtime half, through the API: `tests/runtime/eko404/test_eko404_k02_*.py`.
"""

import json
import unicodedata
from datetime import date
from typing import Any

import pytest
from pydantic import ValidationError

import app.main as main
from app.api.actions import LARGEST_ACTION_BODY, ActionCreate, ActionEdit
from app.main import REQUEST_BODY_LIMIT

LIMIT = 1_000
NOTE = "5a1e0404-0000-4000-8000-0000000000a1"
INSIDE = "Zadzwonić: <script>alert(1)</script> &amp; zażółć gęślą jaźń \U0001f33e\n\r\n\tkoniec  x"
NFD_A = unicodedata.normalize("NFD", "ą")
MODELS = [pytest.param(ActionCreate, id="create"), pytest.param(ActionEdit, id="edit")]


def payload(model: type[ActionEdit], **fields: Any) -> dict[str, Any]:
    base: dict[str, Any] = {"note_id": NOTE} if model is ActionCreate else {}
    return {**base, **fields}


def refusal(model: type[ActionEdit], raw: dict[str, Any]) -> list[dict[str, Any]]:
    with pytest.raises(ValidationError) as refused:
        model.model_validate(raw)
    return [dict(error) for error in refused.value.errors()]


DESCRIPTIONS_REFUSED = {
    "missing": ...,
    "null": None,
    "empty": "",
    "space": " ",
    "tabs": "\t\t",
    "newlines": "\n\r\n",
    "nbsp": " ",
    "ideographic-space": "　",
    "mixed-whitespace": " \t\n 　 ",
    "nul": "x\x00y",
    "lone-surrogate": "x\ud800y",
    "1001": "x" * (LIMIT + 1),
    "1001-after-trimming": "  " + "x" * (LIMIT + 1) + "  ",
    "not-a-string": 5,
}


@pytest.mark.parametrize("model", MODELS)
@pytest.mark.parametrize("case", list(DESCRIPTIONS_REFUSED))
def test_k02_refused_descriptions_name_the_field_and_repeat_no_value(
    model: type[ActionEdit], case: str
) -> None:
    value = DESCRIPTIONS_REFUSED[case]
    raw = payload(model) if value is ... else payload(model, description=value)
    errors = refusal(model, raw)
    assert [e["loc"] for e in errors] == [("description",)]
    if isinstance(value, str) and value.strip():
        for error in errors:
            assert value not in str(error.get("msg", "")) + str(error.get("ctx", ""))


DESCRIPTIONS_STORED = {
    "exactly-1000": ("x" * LIMIT, "x" * LIMIT),
    "trimmed": ("  x  ", "x"),
    "nfd-to-nfc": (unicodedata.normalize("NFD", "Łąka żółta"), "Łąka żółta"),
    # 1 000 characters once composed, 2 000 code points as sent.
    "nfd-longer-than-the-bound": (NFD_A * LIMIT, "ą" * LIMIT),
    "inside-unchanged": (INSIDE, INSIDE.strip()),
}


@pytest.mark.parametrize("model", MODELS)
@pytest.mark.parametrize("case", list(DESCRIPTIONS_STORED))
def test_k02_accepted_descriptions_are_stored_trimmed_and_nfc(
    model: type[ActionEdit], case: str
) -> None:
    sent, kept = DESCRIPTIONS_STORED[case]
    judged = model.model_validate(payload(model, description=sent))
    assert judged.description == kept
    assert unicodedata.is_normalized("NFC", kept)


def test_k02_contrast_one_more_composed_character_is_refused() -> None:
    assert ActionCreate.model_validate(payload(ActionCreate, description=NFD_A * LIMIT))
    errors = refusal(ActionCreate, payload(ActionCreate, description=NFD_A * (LIMIT + 1)))
    assert [e["loc"] for e in errors] == [("description",)]


DUE_DATES_REFUSED = {
    "empty": "",
    "with-a-time": "2026-12-01T10:00",
    "midnight": "2026-12-01T00:00:00",
    "offset": "2026-12-01+01:00",
    "zulu": "2026-12-01Z",
    "midnight-zulu": "2026-12-01T00:00:00Z",
    "february-30": "2026-02-30",
    "not-a-leap-year": "2027-02-29",
    "month-13": "2026-13-01",
    "year-zero": "0000-01-01",
    "five-digit-year": "10000-01-01",
    "compact": "20261201",
    "a-number": 20261201,
    "a-list": ["2026-12-01"],
}


@pytest.mark.parametrize("model", MODELS)
@pytest.mark.parametrize("case", list(DUE_DATES_REFUSED))
def test_k02_refused_due_dates_name_the_field(model: type[ActionEdit], case: str) -> None:
    value = DUE_DATES_REFUSED[case]
    errors = refusal(model, payload(model, description="Zadanie", due_date=value))
    assert [e["loc"] for e in errors] == [("due_date",)]
    if isinstance(value, str) and value:
        for error in errors:
            assert value not in str(error.get("msg", "")) + str(error.get("ctx", ""))


@pytest.mark.parametrize("model", MODELS)
@pytest.mark.parametrize(
    ("sent", "kept"),
    [
        ("2028-02-29", date(2028, 2, 29)),
        ("2020-01-15", date(2020, 1, 15)),
        ("2026-12-01", date(2026, 12, 1)),
        ("9999-12-31", date(9999, 12, 31)),
    ],
)
def test_k02_accepted_due_dates_are_calendar_days(
    model: type[ActionEdit], sent: str, kept: date
) -> None:
    judged = model.model_validate(payload(model, description="Zadanie", due_date=sent))
    assert judged.due_day == kept


@pytest.mark.parametrize("model", MODELS)
def test_k02_an_omitted_or_null_due_date_is_none(model: type[ActionEdit]) -> None:
    for raw in (payload(model, description="x"), payload(model, description="x", due_date=None)):
        assert model.model_validate(raw).due_day is None


def test_k02_contrast_only_the_length_or_only_the_date_changes() -> None:
    accepted = payload(ActionCreate, description="x" * LIMIT, due_date="2026-12-01")
    assert ActionCreate.model_validate(accepted)
    longer = {**accepted, "description": "x" * (LIMIT + 1)}
    assert [e["loc"] for e in refusal(ActionCreate, longer)] == [("description",)]
    timed = {**accepted, "due_date": "2026-12-01T00:00:00"}
    assert [e["loc"] for e in refusal(ActionCreate, timed)] == [("due_date",)]


def test_k02_the_largest_valid_action_body_fits_the_request_body_limit() -> None:
    worst = "\U0001f33e" * (4 * LIMIT)
    sent = json.dumps(
        {"note_id": "urn:uuid:" + NOTE, "description": worst, "due_date": "2026-12-01"},
        ensure_ascii=True,
    )
    assert len(sent.encode("ascii")) <= LARGEST_ACTION_BODY <= REQUEST_BODY_LIMIT


def test_k02_edge_the_app_refuses_to_build_with_a_limit_below_the_largest_action_body(
    backend_env: None, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    # The customer and note bounds are larger; set aside so the action's own check is reached.
    monkeypatch.setattr(main, "LARGEST_CREATE_BODY", 0)
    monkeypatch.setattr(main, "LARGEST_VISIT_BODY", 0)
    monkeypatch.setattr(main, "LARGEST_NOTE_BODY", 0)
    monkeypatch.setattr(main, "REQUEST_BODY_LIMIT", LARGEST_ACTION_BODY - 1)
    with pytest.raises(SystemExit):
        main.create_app()
    refusals = [r.exc_info[1] for r in caplog.records if r.exc_info and r.exc_info[1]]
    assert [str(e) for e in refusals] == ["the request body limit refuses a valid action"]


def test_k02_edge_contrast_the_app_builds_with_the_limit_at_the_largest_action_body(
    backend_env: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(main, "LARGEST_CREATE_BODY", 0)
    monkeypatch.setattr(main, "LARGEST_VISIT_BODY", 0)
    monkeypatch.setattr(main, "LARGEST_NOTE_BODY", 0)
    monkeypatch.setattr(main, "REQUEST_BODY_LIMIT", LARGEST_ACTION_BODY)
    main.create_app()
