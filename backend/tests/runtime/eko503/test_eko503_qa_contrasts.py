"""EKO-5-03, QA's contrasts: scenarios added where a named mutation survived the producers' suite.

Each test pairs a case with its one-element contrast, so it fails when the guarding mechanism is
removed and passes on the shipped code. Runtime, on real PostgreSQL 18, the OIDC stub and the
Google test double; every value is synthetic.
"""

from datetime import timedelta
from typing import Any

import pytest

from tests.runtime.eko301.conftest import REP_A, REP_B
from tests.runtime.eko502.conftest import Mirror, edit, jobs_of, make_customer, plan, record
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
from tests.support import google_double as gd

pytestmark = pytest.mark.runtime

GRANT = "rt-qa-503"
MOVED_START = wall("2026-11-30T15:00:00+01:00")
MOVED_END = wall("2026-11-30T16:00:00+01:00")
MOVED_UTC = "2026-11-30T14:00:00+00:00"


def linked(mirror: Mirror) -> Any:
    rep = mirror.login(REP_A, ["rep"])
    mirror.link(rep, GRANT)
    return rep


@pytest.mark.parametrize("owner", ["record-owner", "another-owner"])
def test_eko503_qa_k01_a_visit_no_longer_its_records_owners_takes_no_google_change(
    mirror: Mirror, owner: str
) -> None:
    """K-01 edge (ADR *Reassignment*): a visit whose event record names another owner than the
    visit's own takes no Google change and counts nowhere, with no transfer mark to stop it.
    Contrast: the same visit still owned by its record's owner takes the same move."""
    rep = linked(mirror)
    mirror.login(REP_B, ["rep"])
    visit_id, event_id = mirrored(mirror, rep)
    if owner == "another-owner":
        mirror.pg.rows(
            "UPDATE visit SET owner_subject = %s WHERE id = %s RETURNING id", (REP_B, visit_id)
        )
    before = visit_row(mirror, visit_id)
    mirror.calendar.edit(GRANT, event_id, start=MOVED_START, end=MOVED_END)

    poll(mirror)

    if owner == "record-owner":
        assert stored_times(mirror, visit_id)[0].isoformat() == MOVED_UTC
        return
    assert visit_row(mirror, visit_id) == before
    # A deletion in that calendar does not count either.
    mirror.calendar.remove(GRANT, event_id)
    mirror.clock.advance(minutes=2)
    poll(mirror)
    assert visit_row(mirror, visit_id) == before
    assert awaiting(mirror, visit_id) is False
    found = record(mirror.pg, visit_id)
    assert found is not None and found["state"] == "confirmed"


@pytest.mark.parametrize("create", ["unconfirmed", "confirmed"])
def test_eko503_qa_k04_an_unconfirmed_create_is_never_read_directly_at_a_due_poll(
    mirror: Mirror, create: str
) -> None:
    """K-04 (iii): a visit whose create was never confirmed is not read directly, at a poll that
    is due and lists the calendar. The producers' test polled before the link was due, so no poll
    ran and the claim held vacuously (M18 survived it). Contrast, one element changed: the same
    visit with its create confirmed, its event absent from the calendar, is read directly once
    and goes into Awaiting decision."""
    rep = linked(mirror)
    if create == "unconfirmed":
        mirror.calendar.modes["insert"] = gd.SERVER_ERROR
    visit_id = plan(rep, make_customer(rep))
    mirror.run()
    found = record(mirror.pg, visit_id)
    assert found is not None
    assert found["state"] == ("pending" if create == "unconfirmed" else "confirmed")
    event_id = str(found["event_id"])
    if create == "confirmed":
        mirror.calendar.remove(GRANT, event_id)
    assert event_id not in mirror.calendar.live(GRANT)
    before = visit_row(mirror, visit_id)
    mirror.clock.advance(minutes=2)
    mirror.calendar.forget()

    poll(mirror)

    assert mirror.calendar.lists(), "no poll listed the calendar"
    if create == "confirmed":
        assert len(mirror.calendar.direct_reads(event_id)) == 1
        assert awaiting(mirror, visit_id) is True
        return
    assert mirror.calendar.direct_reads() == []
    assert visit_row(mirror, visit_id) == before
    assert state_of(rep, visit_id) == "planned"


@pytest.mark.parametrize("when", ["after-the-end", "before-the-end"])
def test_eko503_qa_k07_a_late_update_job_meeting_an_all_day_value_writes_nothing_back(
    mirror: Mirror, when: str
) -> None:
    """K-07 with K-02: an update job queued while the visit was Planned, run once its end has
    passed (Held), meets an all-day value made in Google: it ends unsent, no write-back reaches
    the calendar, nothing is applied. Contrast, one element changed (the job runs one second
    before the end): the application's own times are written back over the all-day value."""
    rep = linked(mirror)
    visit_id, event_id = mirrored(mirror, rep)
    edit(rep, visit_id, start=("2026-11-30", "12:00"), end=("2026-11-30", "13:00"))
    after_edit = visit_row(mirror, visit_id)
    mirror.calendar.edit(
        GRANT, event_id, start=day("2026-12-02"), end=day("2026-12-03"),
        at=mirror.clock.now() + timedelta(seconds=1),
    )  # fmt: skip
    ends = stored_times(mirror, visit_id)[1]
    mirror.clock.at = ends if when == "after-the-end" else ends - timedelta(seconds=1)
    at_google = mirror.calendar.snapshot(GRANT)
    mirror.calendar.forget()

    mirror.run()

    assert visit_row(mirror, visit_id) == after_edit
    assert jobs_of(mirror.pg, visit_id) == []
    if when == "before-the-end":
        [patch] = mirror.calendar.all("patch")
        assert patch.body["start"] == wall("2026-11-30T12:00:00+01:00")
        return
    assert mirror.calendar.snapshot(GRANT) == at_google
    assert [r.operation for r in mirror.calendar.all()] == ["get"]
