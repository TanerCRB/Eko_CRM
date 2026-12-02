"""EKO-4-04 K-02 (ACT-1; gate 1 G-2 A, G-7 A, G-10 A; ADR-0002 *Polish text* and *Now, today*;
ADR-0001 Constraint 3): the description and the due date are judged by the server, whatever client
sends them. Every case is sent straight to the API, on create and on edit; a refusal is a 422 at
its field, repeats no value and stores nothing (an edited action stays byte-equal).

The due day sent is read back as the same day with the process zone set to UTC and to
America/New_York (where the platform can change it). Runtime, on real PostgreSQL and the OIDC stub;
every value is synthetic. The model alone: `tests/unit/test_eko404_k02_description_bound.py`.
"""

import time
import unicodedata
from collections.abc import Iterator
from datetime import UTC, datetime
from typing import Any

import pytest

from tests.runtime.eko201.conftest import Browser, FakeClock
from tests.runtime.eko301.conftest import REP_A, Crm
from tests.runtime.eko401.conftest import customer
from tests.runtime.eko404.conftest import (
    action_count,
    action_rows,
    body,
    create,
    created,
    created_id,
    edit,
    ok,
    own_note,
    raw_action,
    read,
    stored,
)

pytestmark = pytest.mark.runtime

LIMIT = 1_000
NFD_A = unicodedata.normalize("NFD", "ą")
INSIDE = "Zadzwonić: <script>alert(1)</script> &amp; zażółć gęślą jaźń \U0001f33e\nkoniec"


@pytest.fixture(params=["UTC", "America/New_York"])
def process_zone(request: pytest.FixtureRequest, monkeypatch: pytest.MonkeyPatch) -> Iterator[str]:
    zone: str = request.param
    monkeypatch.setenv("TZ", zone)
    if hasattr(time, "tzset"):
        time.tzset()
    yield zone
    monkeypatch.undo()
    if hasattr(time, "tzset"):
        time.tzset()


class Scene:
    def __init__(self, crm: Crm) -> None:
        self.crm = crm
        # 23:30 Warsaw on 1 December: still 1 December in Warsaw, 17:30 on it in New York.
        crm.app.state.clock = FakeClock(datetime(2026, 12, 1, 22, 30, tzinfo=UTC))
        self.rep_a: Browser = crm.login(REP_A, ["rep"])
        self.customer_a = customer(self.rep_a, "Gospodarstwo K02 404")
        self.note_a = own_note(self.rep_a, self.customer_a)
        self.action = created_id(create(self.rep_a, body(self.note_a, "Pierwotny opis")))


@pytest.fixture
def scene(crm: Crm) -> Scene:
    return Scene(crm)


def edit_body(description: Any = "Opis", **fields: Any) -> dict[str, Any]:
    return {"description": description, **fields}


REFUSED_DESCRIPTIONS: dict[str, Any] = {
    "null": None,
    "empty": "",
    "spaces-tabs-newlines": " \t\n\r\n ",
    "nbsp": " ",
    "ideographic-space": "　",
    "nul": "x\u0000y",
    "1001": "x" * (LIMIT + 1),
}


@pytest.mark.parametrize("case", list(REFUSED_DESCRIPTIONS))
def test_k02_a_refused_description_is_422_at_its_field_on_create_and_edit(
    scene: Scene, case: str
) -> None:
    value = REFUSED_DESCRIPTIONS[case]
    rows, action = action_rows(scene.crm.pg), raw_action(scene.crm.pg, scene.action)
    for refused in (
        create(scene.rep_a, body(scene.note_a, value)),
        edit(scene.rep_a, scene.action, edit_body(value)),
    ):
        assert refused.status_code == 422, case
        assert [e["loc"] for e in refused.json()["detail"]] == [["body", "description"]], case
        if isinstance(value, str) and value.strip():
            assert value not in refused.text
    assert action_rows(scene.crm.pg) == rows
    assert raw_action(scene.crm.pg, scene.action) == action


def test_k02_a_missing_description_and_a_lone_surrogate_are_refused(scene: Scene) -> None:
    rows = action_rows(scene.crm.pg)
    missing = create(scene.rep_a, {"note_id": scene.note_a})
    assert [e["loc"] for e in missing.json()["detail"]] == [["body", "description"]]
    assert edit(scene.rep_a, scene.action, {"due_date": None}).status_code == 422
    # A lone surrogate written as an escape: valid JSON text, no valid Unicode string.
    raw = '{"note_id": "' + scene.note_a + '", "description": "x\\ud800y"}'
    lone = scene.rep_a.send(
        "POST", "/api/actions", content=raw, headers={"content-type": "application/json"}
    )
    assert lone.status_code == 422
    assert action_rows(scene.crm.pg) == rows


ACCEPTED_DESCRIPTIONS = {
    "exactly-1000": ("x" * LIMIT, "x" * LIMIT),
    "trimmed": ("  x  ", "x"),
    "nfd-longer-than-the-bound": (NFD_A * LIMIT, "ą" * LIMIT),
    "inside-unchanged": (INSIDE, INSIDE),
}


@pytest.mark.parametrize("case", list(ACCEPTED_DESCRIPTIONS))
def test_k02_an_accepted_description_is_stored_trimmed_and_nfc_on_create_and_edit(
    scene: Scene, case: str
) -> None:
    sent, kept = ACCEPTED_DESCRIPTIONS[case]
    shown = created(create(scene.rep_a, body(scene.note_a, sent)))
    assert shown["description"] == kept
    assert stored(scene.crm.pg, shown["id"])["description"] == kept
    edited = ok(edit(scene.rep_a, scene.action, edit_body(sent)))
    assert edited["description"] == kept
    assert stored(scene.crm.pg, scene.action)["description"] == kept


REFUSED_DUE_DATES: dict[str, Any] = {
    "empty": "",
    "with-a-time": "2026-12-01T10:00",
    "midnight": "2026-12-01T00:00:00",
    "offset": "2026-12-01+01:00",
    "zulu": "2026-12-01Z",
    "february-30": "2026-02-30",
    "not-a-leap-year": "2027-02-29",
    "month-13": "2026-13-01",
    "year-zero": "0000-01-01",
    "five-digit-year": "10000-01-01",
}


@pytest.mark.parametrize("case", list(REFUSED_DUE_DATES))
def test_k02_a_refused_due_date_is_422_at_its_field_never_a_500(scene: Scene, case: str) -> None:
    value = REFUSED_DUE_DATES[case]
    rows, action = action_rows(scene.crm.pg), raw_action(scene.crm.pg, scene.action)
    for refused in (
        create(scene.rep_a, body(scene.note_a, due_date=value)),
        edit(scene.rep_a, scene.action, edit_body(due_date=value)),
    ):
        assert refused.status_code == 422, case
        assert [e["loc"] for e in refused.json()["detail"]] == [["body", "due_date"]], case
    assert action_rows(scene.crm.pg) == rows
    assert raw_action(scene.crm.pg, scene.action) == action


@pytest.mark.parametrize("sent", ["2028-02-29", "2020-01-15", "2026-12-01", "2026-12-02"])
def test_k02_a_due_day_reads_back_as_the_same_day_in_every_process_zone(
    scene: Scene, process_zone: str, sent: str
) -> None:
    shown = created(create(scene.rep_a, body(scene.note_a, due_date=sent)))
    assert shown["due_date"] == sent, process_zone
    assert ok(read(scene.rep_a, shown["id"]))["due_date"] == sent
    assert stored(scene.crm.pg, shown["id"])["due_date"] == sent
    edited = ok(edit(scene.rep_a, scene.action, edit_body(due_date=sent)))
    assert edited["due_date"] == sent


def test_k02_an_omitted_or_null_due_date_is_none_on_create_and_edit(scene: Scene) -> None:
    for payload in (body(scene.note_a), body(scene.note_a, due_date=None)):
        assert created(create(scene.rep_a, payload))["due_date"] is None
    ok(edit(scene.rep_a, scene.action, edit_body(due_date="2026-12-24")))
    assert ok(edit(scene.rep_a, scene.action, edit_body()))["due_date"] is None
    assert stored(scene.crm.pg, scene.action)["due_date"] is None


def test_k02_contrast_only_the_length_or_only_the_date_changes(scene: Scene) -> None:
    count = action_count(scene.crm.pg)
    accepted = body(scene.note_a, "x" * LIMIT, due_date="2026-12-01")
    assert created(create(scene.rep_a, accepted))["due_date"] == "2026-12-01"
    assert action_count(scene.crm.pg) == count + 1
    longer = {**accepted, "description": "x" * (LIMIT + 1)}
    assert create(scene.rep_a, longer).status_code == 422
    timed = {**accepted, "due_date": "2026-12-01T00:00:00"}
    assert create(scene.rep_a, timed).status_code == 422
    assert action_count(scene.crm.pg) == count + 1
