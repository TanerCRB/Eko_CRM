"""EKO-5-03 K-07 (C-2 A; brief *Visit states*; the draft addendum, section 2; Q-2 A, Q-4 A, Q-10 A):
only a Planned visit takes a Google change. A Held (end equal to "now"), Cancelled or
Awaiting-decision visit takes no time change, no deletion and no write-back, judged when the poll
or the job runs.

Runtime, on real PostgreSQL 18, the OIDC stub and the Google test double; every value is synthetic.
"""

from datetime import datetime, timedelta
from typing import Any

import pytest

from tests.runtime.eko301.conftest import REP_A
from tests.runtime.eko502.conftest import Mirror, cancel, edit, jobs_of, stored_flag
from tests.runtime.eko503.conftest import (
    awaiting,
    day,
    mirrored,
    poll,
    state_of,
    stored_times,
    visit_row,
    wall,
)

pytestmark = pytest.mark.runtime

GRANT = "rt-k07-503"
CHANGES = ("new-time", "all-day", "deletion")


def linked(mirror: Mirror) -> Any:
    rep = mirror.login(REP_A, ["rep"])
    mirror.link(rep, GRANT)
    return rep


def change_in_google(mirror: Mirror, change: str, event_id: str) -> None:
    if change == "new-time":
        mirror.calendar.edit(
            GRANT, event_id, start=wall("2026-11-30T15:00:00+01:00"),
            end=wall("2026-11-30T16:00:00+01:00"),
        )  # fmt: skip
    elif change == "all-day":
        mirror.calendar.edit(GRANT, event_id, start=day("2026-12-02"), end=day("2026-12-03"))
    elif change == "deletion":
        mirror.calendar.remove(GRANT, event_id)
    else:
        raise AssertionError(change)


def ends_at(mirror: Mirror, visit_id: str) -> datetime:
    return stored_times(mirror, visit_id)[1]


@pytest.mark.parametrize("change", CHANGES)
def test_eko503_k07_a_held_visit_takes_no_google_change(mirror: Mirror, change: str) -> None:
    rep = linked(mirror)
    visit_id, event_id = mirrored(mirror, rep)
    mirror.clock.at = ends_at(mirror, visit_id)
    rep = mirror.login(REP_A, ["rep"])  # the earlier session expired
    change_in_google(mirror, change, event_id)
    before = visit_row(mirror, visit_id)
    mirror.calendar.forget()

    poll(mirror)
    mirror.run()

    assert visit_row(mirror, visit_id) == before
    assert awaiting(mirror, visit_id) is False
    assert state_of(rep, visit_id) == "held"
    assert mirror.calendar.writes() == []


@pytest.mark.parametrize("change", CHANGES)
def test_eko503_k07_contrast_one_second_before_the_end_the_change_is_taken(
    mirror: Mirror, change: str
) -> None:
    rep = linked(mirror)
    visit_id, event_id = mirrored(mirror, rep)
    mirror.clock.at = ends_at(mirror, visit_id) - timedelta(seconds=1)
    rep = mirror.login(REP_A, ["rep"])  # the earlier session expired
    change_in_google(mirror, change, event_id)
    before = visit_row(mirror, visit_id)
    mirror.calendar.forget()

    poll(mirror)
    mirror.run()

    if change == "new-time":
        assert stored_times(mirror, visit_id)[0].isoformat() == "2026-11-30T14:00:00+00:00"
    elif change == "all-day":
        assert visit_row(mirror, visit_id) == before
        assert [r.operation for r in mirror.calendar.writes()] == ["patch"]
    else:
        assert state_of(rep, visit_id) == "awaiting_decision"


@pytest.mark.parametrize("change", CHANGES)
def test_eko503_k07_a_cancelled_visit_takes_no_google_change(mirror: Mirror, change: str) -> None:
    rep = linked(mirror)
    visit_id, event_id = mirrored(mirror, rep)
    cancel(rep, visit_id)
    change_in_google(mirror, change, event_id)
    before = visit_row(mirror, visit_id)
    mirror.calendar.forget()

    poll(mirror)

    assert visit_row(mirror, visit_id) == before
    assert state_of(rep, visit_id) == "cancelled"
    assert mirror.calendar.all("get") == []
    # The visit's deletion still runs.
    mirror.run()
    assert jobs_of(mirror.pg, visit_id) == []
    assert [r.operation for r in mirror.calendar.writes()] == ["delete"]


def test_eko503_k07_an_awaiting_decision_visit_whose_event_reappears_takes_nothing(
    mirror: Mirror,
) -> None:
    rep = linked(mirror)
    visit_id, event_id = mirrored(mirror, rep)
    stored = mirror.calendar.of(GRANT).pop(event_id)
    poll(mirror)
    assert state_of(rep, visit_id) == "awaiting_decision"
    # The event reappears, live, with new times (Q-5 A).
    mirror.calendar.of(GRANT)[event_id] = stored
    change_in_google(mirror, "new-time", event_id)
    before = visit_row(mirror, visit_id)
    mirror.calendar.forget()
    mirror.clock.advance(minutes=2)

    poll(mirror)
    mirror.run()

    assert visit_row(mirror, visit_id) == before
    assert state_of(rep, visit_id) == "awaiting_decision"
    assert mirror.calendar.writes() == []


def test_eko503_k07_an_update_job_running_after_the_end_ends_unsent_on_a_google_change(
    mirror: Mirror,
) -> None:
    rep = linked(mirror)
    visit_id, event_id = mirrored(mirror, rep)
    edit(rep, visit_id, start=("2026-11-30", "12:00"), end=("2026-11-30", "13:00"))
    after_edit = visit_row(mirror, visit_id)
    queued_at = mirror.clock.now()
    mirror.calendar.edit(
        GRANT, event_id, start=wall("2026-11-30T15:00:00+01:00"),
        end=wall("2026-11-30T16:00:00+01:00"), at=queued_at + timedelta(seconds=1),
    )  # fmt: skip
    mirror.clock.at = ends_at(mirror, visit_id)
    at_google = mirror.calendar.snapshot(GRANT)
    mirror.calendar.forget()

    mirror.run()

    assert visit_row(mirror, visit_id) == after_edit
    assert mirror.calendar.snapshot(GRANT) == at_google
    assert [r.operation for r in mirror.calendar.all()] == ["get"]
    assert jobs_of(mirror.pg, visit_id) == []
    # Q-10 A: the Held visit whose last job ended unsent stays flagged.
    assert stored_flag(mirror.pg, visit_id) is True


def test_eko503_k07_contrast_the_same_late_job_on_a_visit_still_planned_applies_the_change(
    mirror: Mirror,
) -> None:
    rep = linked(mirror)
    visit_id, event_id = mirrored(mirror, rep)
    edit(rep, visit_id, start=("2026-11-30", "12:00"), end=("2026-11-30", "13:00"))
    queued_at = mirror.clock.now()
    mirror.calendar.edit(
        GRANT, event_id, start=wall("2026-11-30T15:00:00+01:00"),
        end=wall("2026-11-30T16:00:00+01:00"), at=queued_at + timedelta(seconds=1),
    )  # fmt: skip
    mirror.clock.at = ends_at(mirror, visit_id) - timedelta(seconds=1)

    mirror.run()

    assert stored_times(mirror, visit_id)[0].isoformat() == "2026-11-30T14:00:00+00:00"
    assert jobs_of(mirror.pg, visit_id) == []


def test_eko503_k07_edge_a_move_into_the_past_is_applied_then_the_visit_is_held(
    mirror: Mirror,
) -> None:
    rep = linked(mirror)
    visit_id, event_id = mirrored(mirror, rep)
    mirror.calendar.edit(
        GRANT, event_id, start=wall("2026-11-02T10:00:00+01:00"),
        end=wall("2026-11-02T11:00:00+01:00"),
    )  # fmt: skip

    poll(mirror)

    assert stored_times(mirror, visit_id)[0].isoformat() == "2026-11-02T09:00:00+00:00"
    assert state_of(rep, visit_id) == "held"
