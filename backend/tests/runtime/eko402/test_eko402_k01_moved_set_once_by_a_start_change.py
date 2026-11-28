"""EKO-4-02 K-01 (glossary "Moved", VIS-9; gate 1 G-6 A, A-5 A): a change of a Planned visit's start
instant sets Moved, once; a change of the own address or the end alone, or a request naming the
start the visit already has, does not. The flag is stored: the by-id read, the all-visits list and
the period list answer it as the change did.

Runtime, on real PostgreSQL and the OIDC stub; every value is synthetic.
"""

from datetime import UTC, datetime
from typing import Any

import pytest

from tests.runtime.eko201.conftest import Browser, FakeClock
from tests.runtime.eko301.conftest import REP_A, Crm
from tests.runtime.eko401.conftest import (
    all_visits,
    customer,
    items,
    period,
    planned,
    read_visit,
    stored_visit,
    visit_body,
)
from tests.runtime.eko402.conftest import DAY, change_body, edit, ok

pytestmark = pytest.mark.runtime


def moved_everywhere(browser: Browser, visit_id: str, day: str) -> set[bool]:
    """Moved as the by-id read, the all-visits list and the list of `day` answer it."""
    found = {read_visit(browser, visit_id).json()["moved"]}
    for listed in (all_visits(browser), period(browser, day)):
        found |= {item["moved"] for item in items(listed) if item["id"] == visit_id}
    return found


@pytest.fixture
def rep_a(crm: Crm) -> Browser:
    return crm.login(REP_A, ["rep"])


def plan_one(browser: Browser, name: str = "Gospodarstwo K01 402", **fields: Any) -> str:
    created = planned(browser, visit_body(customer(browser, name), **fields))
    assert created["moved"] is False
    identifier: str = created["id"]
    return identifier


def test_k01_a_start_change_sets_moved_and_a_second_one_keeps_it(crm: Crm, rep_a: Browser) -> None:
    visit_id = plan_one(rep_a)
    # Contrast: before any change no answer shows the flag.
    assert moved_everywhere(rep_a, visit_id, DAY) == {False}
    first = ok(edit(rep_a, visit_id, change_body((DAY, "11:00"), (DAY, "12:00"))))
    assert first["moved"] is True
    assert moved_everywhere(rep_a, visit_id, DAY) == {True}
    assert stored_visit(crm.pg, visit_id)["moved"] is True
    second = ok(edit(rep_a, visit_id, change_body((DAY, "13:00"), (DAY, "14:00"))))
    assert second["moved"] is True
    assert moved_everywhere(rep_a, visit_id, DAY) == {True}
    row = stored_visit(crm.pg, visit_id)
    assert row["moved"] is True
    assert row["starts_at"] == datetime(2026, 11, 30, 12, 0, tzinfo=UTC)


@pytest.mark.parametrize(
    "body",
    [
        pytest.param(change_body(own_address="Pole za stodołą"), id="own-address-only"),
        pytest.param(change_body((DAY, "10:00"), (DAY, "12:30")), id="end-only"),
        pytest.param(change_body((DAY, "10:00"), (DAY, "11:00")), id="same-start-and-end"),
    ],
)
def test_k01_a_change_that_keeps_the_start_does_not_set_moved(
    crm: Crm, rep_a: Browser, body: dict[str, Any]
) -> None:
    visit_id = plan_one(rep_a)
    changed = ok(edit(rep_a, visit_id, body))
    assert changed["moved"] is False
    assert moved_everywhere(rep_a, visit_id, DAY) == {False}
    assert stored_visit(crm.pg, visit_id)["moved"] is False


def test_k01_the_changes_were_applied_although_moved_stayed_false(rep_a: Browser) -> None:
    """Non-vacuity of the case above: each change did change the visit."""
    visit_id = plan_one(rep_a)
    addressed = ok(edit(rep_a, visit_id, change_body(own_address="Pole za stodołą")))
    assert addressed["own_address"] == "Pole za stodołą"
    longer = ok(edit(rep_a, visit_id, change_body((DAY, "10:00"), (DAY, "12:30"))))
    assert longer["ends_at"] == "2026-11-30T11:30:00Z"
    # Q-3 A: an own address left out of the whole body is none.
    assert longer["own_address"] is None
    assert longer["moved"] is False


def test_k01_contrast_the_same_start_one_minute_later_sets_moved(rep_a: Browser) -> None:
    visit_id = plan_one(rep_a)
    changed = ok(edit(rep_a, visit_id, change_body((DAY, "10:01"), (DAY, "11:00"))))
    assert changed["moved"] is True
    assert moved_everywhere(rep_a, visit_id, DAY) == {True}


@pytest.mark.parametrize(
    "start,end",
    [
        pytest.param(("2026-12-01", "10:00"), ("2026-12-01", "11:00"), id="same-time-other-date"),
        pytest.param((DAY, "15:00"), (DAY, "16:00"), id="same-date-other-time"),
    ],
)
def test_k01_edge_another_date_or_another_time_both_set_moved(
    rep_a: Browser, start: tuple[str, str], end: tuple[str, str]
) -> None:
    visit_id = plan_one(rep_a)
    assert ok(edit(rep_a, visit_id, change_body(start, end)))["moved"] is True


def test_k01_edge_a_visit_in_progress_is_planned_and_moving_it_sets_moved(
    crm: Crm, rep_a: Browser
) -> None:
    visit_id = plan_one(rep_a)
    # 10:00 to 11:00 Warsaw is 09:00Z to 10:00Z: half past nine UTC is inside it.
    crm.app.state.clock = FakeClock(datetime(2026, 11, 30, 9, 30, tzinfo=UTC))
    assert read_visit(rep_a, visit_id).json()["state"] == "planned"
    changed = ok(edit(rep_a, visit_id, change_body((DAY, "10:30"), (DAY, "11:30"))))
    assert (changed["moved"], changed["state"]) == (True, "planned")


def test_k01_edge_a_create_answer_shows_moved_false(rep_a: Browser) -> None:
    created = planned(rep_a, visit_body(customer(rep_a, "Gospodarstwo K01 nowe")))
    assert created["moved"] is False
    assert read_visit(rep_a, created["id"]).json()["moved"] is False
