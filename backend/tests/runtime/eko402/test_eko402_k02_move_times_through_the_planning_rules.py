"""EKO-4-02 K-02 (ADR-0002 *Wall time entered by a user*, ADR-0002-C15, *Europe/Warsaw days*,
ADR-0002-C8; ADR-0001 Constraint 3; gate 1 Q-2 A, Q-3 A): a change's new times are resolved and
refused exactly as a plan's, a refused change stores nothing, and a moved visit is selected by the
Warsaw day of its new start only.

Every request goes to the API directly, never through the SPA. "Byte-equal" is the row as text
(`to_jsonb`). Runtime, on real PostgreSQL and the OIDC stub; every value is synthetic.
"""

import unicodedata
import uuid
from datetime import UTC, datetime
from typing import Any

import pytest

from tests.runtime.eko201.conftest import Browser, FakeClock
from tests.runtime.eko301.conftest import REP_A, REP_B, Crm
from tests.runtime.eko401.conftest import (
    all_visits,
    customer,
    ids,
    period,
    planned,
    raw_visit_row,
    read_visit,
    stored_visit,
    visit_body,
    wall,
)
from tests.runtime.eko402.conftest import change_body, edit, ok, reschedule, times_body

pytestmark = pytest.mark.runtime

NONEXISTENT = "nonexistent_local_time"
AMBIGUOUS = "ambiguous_local_time"
EVE = "2026-10-24"
AUTUMN = "2026-10-25"
SPRING = "2026-03-29"


def errors(response: Any) -> list[tuple[str, list[Any]]]:
    assert response.status_code == 422, response.text[:500]
    return [(e["type"], e["loc"]) for e in response.json()["detail"]]


class Own:
    def __init__(self, crm: Crm) -> None:
        self.crm = crm
        self.rep_a: Browser = crm.login(REP_A, ["rep"])
        self.customer_id = customer(self.rep_a, "Gospodarstwo K02 402")

    def visit(
        self,
        start: tuple[str, str] = (EVE, "10:00"),
        end: tuple[str, str] = (EVE, "11:00"),
        **fields: Any,
    ) -> dict[str, Any]:
        return planned(self.rep_a, visit_body(self.customer_id, start, end, **fields))

    def raw(self, visit_id: str) -> str:
        return raw_visit_row(self.crm.pg, visit_id)


@pytest.fixture
def own(crm: Crm) -> Own:
    # Before every date the scenarios use, so each visit is Planned.
    crm.app.state.clock = FakeClock(datetime(2026, 1, 5, 8, 0, tzinfo=UTC))
    return Own(crm)


REFUSED = {
    ("ambiguous", "start"): ((AUTUMN, "02:30"), (AUTUMN, "04:00"), AMBIGUOUS),
    ("ambiguous", "end"): ((AUTUMN, "01:00"), (AUTUMN, "02:30"), AMBIGUOUS),
    ("nonexistent", "start"): ((SPRING, "02:30"), (SPRING, "04:00"), NONEXISTENT),
    ("nonexistent", "end"): ((SPRING, "01:00"), (SPRING, "02:30"), NONEXISTENT),
}


@pytest.mark.parametrize("operation", ["edit", "reschedule"])
@pytest.mark.parametrize("case", sorted(REFUSED), ids=lambda c: "-".join(c))
def test_k02_a_time_the_clocks_skip_or_repeat_is_refused_at_its_field_and_stores_nothing(
    own: Own, case: tuple[str, str], operation: str
) -> None:
    visit_id = own.visit()["id"]
    before = own.raw(visit_id)
    start, end, reason = REFUSED[case]
    send = edit if operation == "edit" else reschedule
    response = send(own.rep_a, visit_id, times_body(start, end))
    assert errors(response) == [(reason, ["body", case[1]])]
    assert "02:30" not in response.text and "2026-" not in response.text
    assert own.raw(visit_id) == before


@pytest.mark.parametrize("operation", ["edit", "reschedule"])
def test_k02_an_end_not_after_the_start_is_refused_at_the_end(own: Own, operation: str) -> None:
    visit_id = own.visit()["id"]
    before = own.raw(visit_id)
    send = edit if operation == "edit" else reschedule
    for end in ("12:00", "11:59", "09:00"):
        response = send(own.rep_a, visit_id, times_body((EVE, "12:00"), (EVE, end)))
        # The 422 and its field, not only "nothing stored": the CHECK would refuse it as a 500.
        assert [loc for _, loc in errors(response)] == [["body", "end"]], end
    assert own.raw(visit_id) == before
    # Contrast: one minute after the new start is accepted.
    accepted = ok(send(own.rep_a, visit_id, times_body((EVE, "12:00"), (EVE, "12:01"))))
    assert accepted["ends_at"] == "2026-10-24T10:01:00Z"


def test_k02_a_move_across_the_autumn_change_selects_the_new_day_only(own: Own) -> None:
    created = own.visit()
    visit_id = created["id"]
    # Contrast: the old day's list held the visit before the move.
    assert visit_id in ids(period(own.rep_a, EVE, EVE))
    moved = ok(edit(own.rep_a, visit_id, change_body((AUTUMN, "23:30"), ("2026-10-26", "00:30"))))
    assert moved["starts_at"] == "2026-10-25T22:30:00Z"
    assert visit_id in ids(period(own.rep_a, AUTUMN, AUTUMN))
    assert visit_id not in ids(period(own.rep_a, EVE, EVE))
    row = stored_visit(own.crm.pg, visit_id)
    assert row["starts_at"] == datetime(2026, 10, 25, 22, 30, tzinfo=UTC)
    assert (row["id"], row["customer_id"], row["owner_subject"]) == (
        visit_id,
        own.customer_id,
        REP_A,
    )
    assert (moved["id"], moved["customer"]["id"]) == (visit_id, own.customer_id)


def test_k02_contrast_the_hour_after_the_repeated_one_is_accepted(own: Own) -> None:
    visit_id = own.visit()["id"]
    moved = ok(edit(own.rep_a, visit_id, change_body((AUTUMN, "03:30"), (AUTUMN, "04:30"))))
    assert moved["starts_at"] == "2026-10-25T02:30:00Z"
    assert stored_visit(own.crm.pg, visit_id)["starts_at"] == datetime(
        2026, 10, 25, 2, 30, tzinfo=UTC
    )


def test_k02_edge_a_new_start_after_the_end_it_keeps_is_refused_at_the_end(own: Own) -> None:
    visit_id = own.visit()["id"]
    before = own.raw(visit_id)
    response = edit(own.rep_a, visit_id, change_body((EVE, "11:30"), (EVE, "11:00")))
    assert [loc for _, loc in errors(response)] == [["body", "end"]]
    assert own.raw(visit_id) == before


WRONG_FORMS: dict[str, tuple[Any, list[Any]]] = {
    "time-with-offset": (wall(EVE, "10:00+02:00"), ["body", "start", "time"]),
    "time-with-zone": (wall(EVE, "10:00Z"), ["body", "start", "time"]),
    "time-24:00": (wall(EVE, "24:00"), ["body", "start", "time"]),
    "date-impossible": (wall("2026-02-30", "10:00"), ["body", "start", "date"]),
    "date-out-of-range": (wall("0000-01-01", "10:00"), ["body", "start", "date"]),
    "instant-instead-of-wall-time": ("2026-10-24T09:00:00Z", ["body", "start"]),
}


@pytest.mark.parametrize("case", sorted(WRONG_FORMS))
def test_k02_edge_a_wall_time_in_any_other_form_is_a_422_and_stores_nothing(
    own: Own, case: str
) -> None:
    visit_id = own.visit()["id"]
    before = own.raw(visit_id)
    start, loc = WRONG_FORMS[case]
    body = change_body()
    body["start"] = start
    response = edit(own.rep_a, visit_id, body)
    assert [found for _, found in errors(response)] == [loc]
    assert own.raw(visit_id) == before


@pytest.mark.parametrize(
    "field,value",
    [
        ("customer_id", str(uuid.uuid4())),
        ("owner_subject", REP_B),
        ("owner", REP_B),
        ("id", str(uuid.uuid4())),
        ("moved", False),
        ("state", "planned"),
    ],
    ids=["customer_id", "owner_subject", "owner", "id", "moved", "state"],
)
def test_k02_edge_a_customer_owner_or_identifier_in_the_body_is_an_unknown_field(
    own: Own, field: str, value: Any
) -> None:
    visit_id = own.visit()["id"]
    before = own.raw(visit_id)
    response = edit(
        own.rep_a, visit_id, change_body((EVE, "12:00"), (EVE, "13:00"), **{field: value})
    )
    assert errors(response) == [("extra_forbidden", ["body", field])]
    assert "input" not in response.json()["detail"][0]
    assert own.raw(visit_id) == before


def test_k02_edge_reschedule_refuses_an_own_address_as_an_unknown_field(own: Own) -> None:
    visit_id = own.visit(own_address="Pole przy drodze")["id"]
    before = own.raw(visit_id)
    body = {**times_body((EVE, "12:00"), (EVE, "13:00")), "own_address": "Inne pole"}
    assert errors(reschedule(own.rep_a, visit_id, body)) == [
        ("extra_forbidden", ["body", "own_address"])
    ]
    assert own.raw(visit_id) == before
    # Contrast: the times alone are rescheduled, and the own address is kept.
    kept = ok(reschedule(own.rep_a, visit_id, times_body((EVE, "12:00"), (EVE, "13:00"))))
    assert kept["own_address"] == "Pole przy drodze"


@pytest.mark.parametrize("given", ["omitted", None, "", "   \t "])
def test_k02_edge_an_own_address_not_given_on_an_edit_means_none(own: Own, given: Any) -> None:
    visit_id = own.visit(own_address="Pole przy drodze")["id"]
    body = change_body((EVE, "10:00"), (EVE, "11:00"))
    if given != "omitted":
        body["own_address"] = given
    assert ok(edit(own.rep_a, visit_id, body))["own_address"] is None
    assert stored_visit(own.crm.pg, visit_id)["own_address"] is None


def test_k02_edge_an_own_address_follows_the_create_rules(own: Own) -> None:
    visit_id = own.visit()["id"]
    marker = "Polna-k02-"
    accepted = marker + "a" * (200 - len(marker))
    assert (
        ok(
            edit(
                own.rep_a,
                visit_id,
                change_body((EVE, "10:00"), (EVE, "11:00"), own_address=accepted),
            )
        )["own_address"]
        == accepted
    )
    before = own.raw(visit_id)
    refused = edit(own.rep_a, visit_id, change_body(own_address=accepted + "a"))
    assert [loc for _, loc in errors(refused)] == [["body", "own_address"]]
    assert marker not in refused.text
    assert own.raw(visit_id) == before
    decomposed = unicodedata.normalize("NFD", "  Zażółć 7 <b>pole</b>  ")
    shown = ok(edit(own.rep_a, visit_id, change_body(own_address=decomposed)))
    assert shown["own_address"] == unicodedata.normalize("NFC", "Zażółć 7 <b>pole</b>")


@pytest.mark.parametrize(
    "day,start,end,starts_at,ends_at",
    [
        # The 23-hour day: 01:30 CET to 03:30 CEST is one hour.
        (SPRING, "01:30", "03:30", "2026-03-29T00:30:00Z", "2026-03-29T01:30:00Z"),
        # The 25-hour day: 01:30 CEST to 03:30 CET is three hours.
        (AUTUMN, "01:30", "03:30", "2026-10-24T23:30:00Z", "2026-10-25T02:30:00Z"),
    ],
)
def test_k02_edge_a_move_onto_the_23_and_25_hour_days(
    own: Own, day: str, start: str, end: str, starts_at: str, ends_at: str
) -> None:
    visit_id = own.visit()["id"]
    moved = ok(edit(own.rep_a, visit_id, change_body((day, start), (day, end))))
    assert (moved["starts_at"], moved["ends_at"]) == (starts_at, ends_at)
    assert visit_id in ids(period(own.rep_a, day, day))


def test_k02_edge_a_move_into_the_past_is_accepted_and_held_at_once(crm: Crm, own: Own) -> None:
    visit_id = own.visit(("2026-11-30", "10:00"), ("2026-11-30", "11:00"))["id"]
    crm.app.state.clock = FakeClock(datetime(2026, 11, 26, 12, 0, tzinfo=UTC))
    moved = ok(
        edit(own.rep_a, visit_id, change_body(("2026-11-20", "10:00"), ("2026-11-20", "11:00")))
    )
    assert (moved["state"], moved["moved"]) == ("held", True)
    assert read_visit(own.rep_a, visit_id).json()["state"] == "held"


def test_k02_edge_the_moved_visit_takes_its_new_place_in_the_start_order(own: Own) -> None:
    first = own.visit((EVE, "08:00"), (EVE, "09:00"))["id"]
    second = own.visit((EVE, "10:00"), (EVE, "11:00"))["id"]
    assert ids(period(own.rep_a, EVE, EVE)) == [first, second]
    ok(edit(own.rep_a, first, change_body((EVE, "12:00"), (EVE, "13:00"))))
    assert ids(period(own.rep_a, EVE, EVE)) == [second, first]
    assert ids(all_visits(own.rep_a)) == [second, first]


def test_k02_edge_a_malformed_visit_identifier_is_a_422(own: Own) -> None:
    for send in (edit, reschedule):
        response = send(own.rep_a, "not-a-uuid", change_body())
        assert response.status_code == 422, response.text
