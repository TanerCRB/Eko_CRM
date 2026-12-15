"""EKO-5-03 K-02 (VIS-4, VIS-9; ADR-0006 *What does not flow back*, *Read before write*; the draft
addendum, section 4, Q-A2 A): a Google start or end change updates the visit's date, time and
duration, and a start change sets Moved; other Google fields change nothing; a time the visit cannot
hold is not applied and the application's own values are written back, once, conditional on the
version read. Both read paths are exercised: the poll's list and an update job's direct read.

Runtime, on real PostgreSQL 18, the OIDC stub and the Google test double; every value is synthetic.
"""

from datetime import timedelta
from typing import Any

import pytest

from tests.runtime.eko301.conftest import REP_A
from tests.runtime.eko502.conftest import Mirror, edit, jobs_of, stored_flag
from tests.runtime.eko503.conftest import (
    awaiting,
    day,
    mirrored,
    poll,
    stored_times,
    visit_row,
    visit_values,
    wall,
)
from tests.support import google_double as gd

pytestmark = pytest.mark.runtime

GRANT = "rt-k02-503"


def linked(mirror: Mirror) -> Any:
    rep = mirror.login(REP_A, ["rep"])
    mirror.link(rep, GRANT)
    return rep


def iso(mirror: Mirror, visit_id: str) -> tuple[str, str]:
    starts, ends = stored_times(mirror, visit_id)
    return starts.isoformat(), ends.isoformat()


@pytest.mark.parametrize(
    "start, end, expected",
    [
        # The start date alone changes (the time stays 10:00).
        (
            "2026-12-01T10:00:00+01:00",
            "2026-12-01T11:00:00+01:00",
            ("2026-12-01T09:00:00+00:00", "2026-12-01T10:00:00+00:00"),
        ),
        # The start time alone changes (the date stays).
        (
            "2026-11-30T08:30:00+01:00",
            "2026-11-30T11:00:00+01:00",
            ("2026-11-30T07:30:00+00:00", "2026-11-30T10:00:00+00:00"),
        ),
        # Across midnight.
        (
            "2026-11-30T23:30:00+01:00",
            "2026-12-01T00:30:00+01:00",
            ("2026-11-30T22:30:00+00:00", "2026-11-30T23:30:00+00:00"),
        ),
    ],
    ids=["date-only", "time-only", "across-midnight"],
)
def test_eko503_k02_a_google_start_change_updates_the_times_and_sets_moved(
    mirror: Mirror, start: str, end: str, expected: tuple[str, str]
) -> None:
    rep = linked(mirror)
    visit_id, event_id = mirrored(mirror, rep)
    assert visit_values(mirror, visit_id)["moved"] is False
    mirror.calendar.edit(GRANT, event_id, start=wall(start), end=wall(end))
    mirror.calendar.forget()

    poll(mirror)

    assert iso(mirror, visit_id) == expected
    assert visit_values(mirror, visit_id)["moved"] is True
    assert mirror.calendar.writes() == []


def test_eko503_k02_contrast_an_end_only_change_keeps_moved_unset(mirror: Mirror) -> None:
    rep = linked(mirror)
    visit_id, event_id = mirrored(mirror, rep)
    mirror.calendar.edit(GRANT, event_id, end=wall("2026-11-30T12:30:00+01:00"))

    poll(mirror)

    assert iso(mirror, visit_id) == ("2026-11-30T09:00:00+00:00", "2026-11-30T11:30:00+00:00")
    assert visit_values(mirror, visit_id)["moved"] is False


@pytest.mark.parametrize(
    "changes",
    [
        {"summary": "Zmieniony tytul"},
        {"location": "Inne miejsce 1"},
        {"description": "inny opis"},
        {"colorId": "5"},
        {"reminders": {"useDefault": False, "overrides": [{"method": "popup", "minutes": 5}]}},
    ],
    ids=["title", "location", "description", "colour", "reminders"],
)
def test_eko503_k02_another_field_changed_in_google_changes_nothing(
    mirror: Mirror, changes: dict[str, Any]
) -> None:
    rep = linked(mirror)
    visit_id, event_id = mirrored(mirror, rep)
    # The application's change is pending; Google's edit of another field comes later.
    edit(rep, visit_id, start=("2026-11-30", "12:00"), end=("2026-11-30", "13:00"))
    after_edit = visit_row(mirror, visit_id)
    mirror.calendar.edit(GRANT, event_id, at=mirror.clock.now() + timedelta(minutes=1), **changes)
    mirror.clock.advance(minutes=2)
    mirror.calendar.forget()

    poll(mirror)

    assert visit_row(mirror, visit_id) == after_edit
    assert mirror.calendar.writes() == []
    mirror.run()
    [patch] = mirror.calendar.all("patch")
    assert patch.body["start"] == wall("2026-11-30T12:00:00+01:00")


CANNOT_HOLD = {
    "all-day": (day("2026-12-02"), day("2026-12-03")),
    "all-day-several": (day("2026-12-02"), day("2026-12-05")),
    "end-before-start": (wall("2026-11-30T12:00:00+01:00"), wall("2026-11-30T11:00:00+01:00")),
    "end-equal-start": (wall("2026-11-30T12:00:00+01:00"), wall("2026-11-30T12:00:00+01:00")),
}


def assert_written_back_once(mirror: Mirror, start: dict[str, str], version: str) -> None:
    [patch] = mirror.calendar.all("patch")
    assert patch.body["start"] == start
    assert patch.headers.get("If-Match") == version
    assert patch.params.get("sendUpdates") == ["none"]
    assert "attendees" not in patch.body


@pytest.mark.parametrize("case", sorted(CANNOT_HOLD))
def test_eko503_k02_a_time_the_visit_cannot_hold_is_written_back_through_the_poll(
    mirror: Mirror, case: str
) -> None:
    rep = linked(mirror)
    visit_id, event_id = mirrored(mirror, rep)
    start, end = CANNOT_HOLD[case]
    mirror.calendar.edit(GRANT, event_id, start=start, end=end)
    version = mirror.calendar.of(GRANT)[event_id].etag
    before = visit_row(mirror, visit_id)
    mirror.calendar.forget()

    poll(mirror)
    mirror.run()

    assert visit_row(mirror, visit_id) == before
    assert awaiting(mirror, visit_id) is False
    assert_written_back_once(mirror, wall("2026-11-30T10:00:00+01:00"), version)
    stored = mirror.calendar.of(GRANT)[event_id].body
    assert stored["start"] == wall("2026-11-30T10:00:00+01:00")
    # The next cycle finds nothing left to correct.
    mirror.calendar.forget()
    mirror.clock.advance(minutes=2)
    poll(mirror)
    mirror.run()
    assert mirror.calendar.writes() == []


@pytest.mark.parametrize("case", sorted(CANNOT_HOLD))
def test_eko503_k02_a_time_the_visit_cannot_hold_is_written_back_through_an_update_job(
    mirror: Mirror, case: str
) -> None:
    rep = linked(mirror)
    visit_id, event_id = mirrored(mirror, rep)
    edit(rep, visit_id, start=("2026-11-30", "12:00"), end=("2026-11-30", "13:00"))
    after_edit = visit_row(mirror, visit_id)
    start, end = CANNOT_HOLD[case]
    # Google's value is later than the application's change: it would win if it could be held.
    mirror.calendar.edit(
        GRANT, event_id, start=start, end=end, at=mirror.clock.now() + timedelta(minutes=1)
    )
    version = mirror.calendar.of(GRANT)[event_id].etag
    mirror.clock.advance(minutes=2)
    mirror.calendar.forget()

    mirror.run()

    assert visit_row(mirror, visit_id) == after_edit
    assert_written_back_once(mirror, wall("2026-11-30T12:00:00+01:00"), version)
    assert jobs_of(mirror.pg, visit_id) == []


def test_eko503_k02_contrast_midnight_to_midnight_as_date_times_is_applied(mirror: Mirror) -> None:
    rep = linked(mirror)
    visit_id, event_id = mirrored(mirror, rep)
    mirror.calendar.edit(
        GRANT, event_id, start=wall("2026-12-02T00:00:00+01:00"),
        end=wall("2026-12-03T00:00:00+01:00"),
    )  # fmt: skip
    mirror.calendar.forget()

    poll(mirror)
    mirror.run()

    assert iso(mirror, visit_id) == ("2026-12-01T23:00:00+00:00", "2026-12-02T23:00:00+00:00")
    assert mirror.calendar.writes() == []


def test_eko503_k02_edge_the_same_instant_in_another_offset_is_no_change(mirror: Mirror) -> None:
    rep = linked(mirror)
    visit_id, event_id = mirrored(mirror, rep)
    before = visit_row(mirror, visit_id)
    mirror.calendar.edit(
        GRANT, event_id, start={"dateTime": "2026-11-30T09:00:00Z", "timeZone": "UTC"},
        end={"dateTime": "2026-11-30T05:00:00-05:00", "timeZone": "America/New_York"},
    )  # fmt: skip

    poll(mirror)
    mirror.run()

    assert visit_row(mirror, visit_id) == before


def test_eko503_k02_edge_a_move_across_the_dst_change_is_compared_as_instants(
    mirror: Mirror,
) -> None:
    rep = linked(mirror)
    visit_id, event_id = mirrored(
        mirror, rep, start=("2027-03-27", "10:00"), end=("2027-03-27", "11:00")
    )
    mirror.calendar.edit(
        GRANT, event_id, start=wall("2027-03-28T10:00:00+02:00"),
        end=wall("2027-03-28T11:00:00+02:00"),
    )  # fmt: skip

    poll(mirror)

    assert iso(mirror, visit_id) == ("2027-03-28T08:00:00+00:00", "2027-03-28T09:00:00+00:00")
    assert visit_values(mirror, visit_id)["moved"] is True


def test_eko503_k02_edge_r11_a_title_edit_after_an_applied_move_keeps_the_later_app_edit(
    mirror: Mirror,
) -> None:
    rep = linked(mirror)
    visit_id, event_id = mirrored(mirror, rep)
    # U1: a Google move, applied.
    mirror.calendar.edit(
        GRANT, event_id, start=wall("2026-11-30T15:00:00+01:00"),
        end=wall("2026-11-30T16:00:00+01:00"), at=mirror.clock.now(),
    )  # fmt: skip
    poll(mirror)
    assert iso(mirror, visit_id)[0] == "2026-11-30T14:00:00+00:00"
    # T > U1: an application edit, its job pending.
    mirror.clock.advance(minutes=1)
    edit(rep, visit_id, start=("2026-11-30", "17:00"), end=("2026-11-30", "18:00"))
    # U2 > T: a Google title-only edit.
    mirror.calendar.edit(GRANT, event_id, summary="Tytul", at=mirror.clock.now() + timedelta(
        seconds=30))  # fmt: skip
    mirror.clock.advance(minutes=1)

    poll(mirror)
    mirror.run()

    assert iso(mirror, visit_id)[0] == "2026-11-30T16:00:00+00:00"
    stored = mirror.calendar.of(GRANT)[event_id].body
    assert stored["start"] == wall("2026-11-30T17:00:00+01:00")


def test_eko503_k02_edge_a_write_back_answered_500_keeps_the_visit_and_flags_it(
    mirror: Mirror,
) -> None:
    rep = linked(mirror)
    visit_id, event_id = mirrored(mirror, rep)
    mirror.calendar.edit(GRANT, event_id, start=day("2026-12-02"), end=day("2026-12-03"))
    before = visit_row(mirror, visit_id)
    mirror.calendar.script["patch"] = [gd.SERVER_ERROR]

    poll(mirror)
    mirror.run()

    assert visit_row(mirror, visit_id) == before
    assert stored_flag(mirror.pg, visit_id) is True
    [job] = jobs_of(mirror.pg, visit_id)
    assert job["attempts"] == 1
    mirror.clock.advance(seconds=30)
    mirror.run()
    assert stored_flag(mirror.pg, visit_id) is False
    assert mirror.calendar.of(GRANT)[event_id].body["start"] == wall("2026-11-30T10:00:00+01:00")
