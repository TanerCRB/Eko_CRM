"""EKO-5-03, QA's contrasts for fix round 2: places where a rule is written twice (a read-time
copy and a copy under a row lock, or a poll's copy and a job's) and so a mutation of one copy is
hidden by the other. Each test observes the one copy before the other can act. Mutations killed
(the identifiers of the mutation pass of PR #386):

- M-EKO-5-03-05: `read_owner_events` stops requiring the visit's owner to be the record's owner
  (`TrackedEvent.takes_changes`, the read-time copy).
- M-EKO-5-03-90: the same read stops leaving out a record whose removal is queued (EKO-5-06; until
  then, a visit that carries a transfer mark).
- M-EKO-5-03-29: `read_owner_events` stops requiring the record to be "confirmed", so a record the
  application already deleted (or whose removal was not carried out) is compared by the poll.
- M-EKO-5-03-38: `queue_jobs` stops filtering an update to a live record, so the edit of a visit
  Awaiting decision queues a job for its "deleted" record (the job's own guard would end it unsent).
- M-EKO-5-03-58: the row-locked Planned condition of `apply_provider_times` accepts a visit whose
  end is exactly `now` (`ends_at >= now`).
- M-EKO-5-03-59: the poll no longer requires the visit to be Planned, so it queues the write-back
  of a time a Held visit cannot hold (the job's own guard would end it unsent).

The lock-time copies of the owner and removal conditions refuse the same writes, so the first two
are observed before any lock: through a direct read of an absent event, and a queued job. The
reference pattern is `test_eko503_qa_fix1_contrasts`; its plant helper is copied here. Runtime, on
real PostgreSQL 18, the OIDC stub and the Google test double; every value is synthetic.
"""

from datetime import timedelta
from typing import Any

import pytest

from tests.runtime.eko301.conftest import REP_A, REP_B
from tests.runtime.eko401.conftest import visit_url
from tests.runtime.eko502.conftest import (
    Mirror,
    edit,
    jobs_of,
    make_customer,
    plan,
    record,
)
from tests.runtime.eko503.conftest import (
    During,
    awaiting,
    day,
    mirrored,
    plant,
    poll,
    queue_rows,
    state_of,
    stored_times,
    visit_row,
    wall,
)

pytestmark = pytest.mark.runtime

GRANT = "rt-qa-fix2-503"
MOVED_START = wall("2026-11-30T15:00:00+01:00")
MOVED_END = wall("2026-11-30T16:00:00+01:00")
MOVED_UTC = "2026-11-30T14:00:00+00:00"
ALL_DAY = {"start": day("2026-12-02"), "end": day("2026-12-03")}


def linked_pair(mirror: Mirror) -> Any:
    rep = mirror.login(REP_A, ["rep"])
    mirror.link(rep, GRANT)
    mirror.login(REP_B, ["rep"])
    return rep


def record_row(mirror: Mirror, visit_id: str) -> list[str]:
    return sorted(
        str(r[0])
        for r in mirror.pg.rows(
            "SELECT to_jsonb(t)::text FROM calendar_event t WHERE visit_id = %s", (visit_id,)
        )
    )


# M-EKO-5-03-05 and M-EKO-5-03-90: the read-time owner and removal conditions -------------------


def google_change(mirror: Mirror, event_id: str, case: str) -> None:
    """The change the poll acts on: the event gone from Google, or turned into an all-day one."""
    if case == "deleted":
        mirror.calendar.remove(GRANT, event_id)
    else:
        mirror.calendar.edit(
            GRANT, event_id, **ALL_DAY, at=mirror.clock.now() + timedelta(seconds=1)
        )
    mirror.calendar.forget()


@pytest.mark.parametrize("case", ["deleted", "all-day"])
@pytest.mark.parametrize("planted", ["owner-only", "removal-only"])
def test_eko503_qa_fix2_read_time_owner_and_removal_filters_keep_the_poll_from_acting(
    mirror: Mirror, planted: str, case: str
) -> None:
    """With the owner moved and no removal queued, or a removal queued without moving the owner,
    the poll of the record's owner does not touch the visit at all: no direct read of an event
    Google no longer lists, and no write-back queued for an all-day time, before any row lock is
    taken (kills M-EKO-5-03-05 on owner-only and M-EKO-5-03-90 on removal-only)."""
    rep = linked_pair(mirror)
    visit_id, event_id = mirrored(mirror, rep)
    plant(mirror, visit_id, planted)
    before = visit_row(mirror, visit_id)
    queue_before = queue_rows(mirror)
    google_change(mirror, event_id, case)

    poll(mirror)

    assert mirror.calendar.direct_reads() == []
    assert awaiting(mirror, visit_id) is False
    assert queue_rows(mirror) == queue_before
    assert visit_row(mirror, visit_id) == before


@pytest.mark.parametrize("case", ["deleted", "all-day"])
def test_eko503_qa_fix2_contrast_with_nothing_planted_the_poll_reads_directly_or_queues(
    mirror: Mirror, case: str
) -> None:
    """Contrast of the test above, nothing planted: the direct read of the absent event is made
    and the visit goes into Awaiting decision; the all-day write-back is queued, one job."""
    rep = linked_pair(mirror)
    visit_id, event_id = mirrored(mirror, rep)
    google_change(mirror, event_id, case)

    poll(mirror)

    if case == "deleted":
        assert len(mirror.calendar.direct_reads()) == 1
        assert awaiting(mirror, visit_id) is True
    else:
        assert len(jobs_of(mirror.pg, visit_id)) == 1


# M-EKO-5-03-29: the record-state half of the read-time exclusion -------------------------------


@pytest.mark.parametrize("stored", ["deleted", "removal_not_carried_out"])
def test_eko503_qa_fix2_a_record_not_confirmed_is_left_out_of_the_poll_comparison(
    mirror: Mirror, stored: str
) -> None:
    """A record the application already holds as "deleted" (or "removal not carried out") with
    its visit still Planned is not compared: an event absent from Google is not read directly and
    the visit stays as it was (kills M-EKO-5-03-29). Contrast: the same record "confirmed" is
    read directly."""
    rep = mirror.login(REP_A, ["rep"])
    mirror.link(rep, GRANT)
    visit_id, event_id = mirrored(mirror, rep)
    other_id = plan(
        rep, make_customer(rep), start=("2026-12-01", "10:00"), end=("2026-12-01", "11:00")
    )
    mirror.run()
    found = record(mirror.pg, other_id)
    assert found is not None
    mirror.pg.rows(
        "UPDATE calendar_event SET state = %s WHERE visit_id = %s RETURNING id",
        (stored, visit_id),
    )
    before = (visit_row(mirror, visit_id), record_row(mirror, visit_id))
    mirror.calendar.remove(GRANT, event_id)
    mirror.calendar.edit(
        GRANT,
        found["event_id"],
        start=wall("2026-12-01T15:00:00+01:00"),
        end=wall("2026-12-01T16:00:00+01:00"),
        at=mirror.clock.now() + timedelta(seconds=1),
    )
    mirror.calendar.forget()

    poll(mirror)

    # The poll ran for this owner: the second, Planned visit took Google's move in the same pass.
    assert stored_times(mirror, other_id)[0].isoformat() == "2026-12-01T14:00:00+00:00"

    assert mirror.calendar.direct_reads() == []
    assert awaiting(mirror, visit_id) is False
    assert (visit_row(mirror, visit_id), record_row(mirror, visit_id)) == before


def test_eko503_qa_fix2_contrast_a_confirmed_record_absent_from_google_is_read_directly(
    mirror: Mirror,
) -> None:
    rep = mirror.login(REP_A, ["rep"])
    mirror.link(rep, GRANT)
    visit_id, event_id = mirrored(mirror, rep)
    mirror.calendar.remove(GRANT, event_id)
    mirror.calendar.forget()

    poll(mirror)

    assert len(mirror.calendar.direct_reads(event_id)) == 1
    assert awaiting(mirror, visit_id) is True


# M-EKO-5-03-38: the update queued at an edit, queue half ---------------------------------------


@pytest.mark.parametrize("when", ["before-the-end", "after-the-end"])
def test_eko503_qa_fix2_an_edit_of_a_visit_awaiting_decision_queues_no_job(
    mirror: Mirror, when: str
) -> None:
    """The edit itself leaves the queue as it was: no update job for the "deleted" record,
    observed right after the edit and before any job pass (kills M-EKO-5-03-38; the job's own
    guard would end such a job unsent, which a test after `run()` cannot tell)."""
    rep = mirror.login(REP_A, ["rep"])
    mirror.link(rep, GRANT)
    visit_id, event_id = mirrored(mirror, rep)
    mirror.calendar.remove(GRANT, event_id)
    poll(mirror)
    assert awaiting(mirror, visit_id) is True
    if when == "after-the-end":
        mirror.clock.at = stored_times(mirror, visit_id)[1] + timedelta(hours=1)
        rep = mirror.login(REP_A, ["rep"])  # the earlier session expired
    mirror.calendar.forget()
    queue_before = queue_rows(mirror)

    edit(rep, visit_id, start=("2026-12-01", "12:00"), end=("2026-12-01", "13:00"))

    assert state_of(rep, visit_id) == "awaiting_decision"
    assert jobs_of(mirror.pg, visit_id) == []
    assert queue_rows(mirror) == queue_before


def test_eko503_qa_fix2_contrast_the_same_edit_of_a_planned_visit_queues_one_update(
    mirror: Mirror,
) -> None:
    rep = mirror.login(REP_A, ["rep"])
    mirror.link(rep, GRANT)
    visit_id, _ = mirrored(mirror, rep)

    edit(rep, visit_id, start=("2026-12-01", "12:00"), end=("2026-12-01", "13:00"))

    assert [job["kind"] for job in jobs_of(mirror.pg, visit_id)] == ["update_event"]


@pytest.mark.parametrize("when", ["before-the-end", "after-the-end"])
def test_eko503_qa_fix2_contrast_a_planned_visit_edited_before_or_after_its_end(
    mirror: Mirror, when: str
) -> None:
    """Contrast of the test above, for a Planned visit: before its end an edit queues exactly one
    update. After its end the visit is Held and the edit is refused, so nothing is queued."""
    rep = mirror.login(REP_A, ["rep"])
    mirror.link(rep, GRANT)
    visit_id, _ = mirrored(mirror, rep)
    if when == "after-the-end":
        mirror.clock.at = stored_times(mirror, visit_id)[1] + timedelta(hours=1)
        rep = mirror.login(REP_A, ["rep"])  # the earlier session expired
    body = {
        "start": {"date": "2026-12-01", "time": "12:00"},
        "end": {"date": "2026-12-01", "time": "13:00"},
    }
    answer = rep.send("PUT", visit_url(visit_id), json=body)
    kinds = [job["kind"] for job in jobs_of(mirror.pg, visit_id)]
    if when == "before-the-end":
        assert (answer.status_code, kinds) == (200, ["update_event"])
    else:
        assert (answer.status_code, kinds) == (409, [])


# M-EKO-5-03-58: the row-locked Planned condition at the boundary -------------------------------


@pytest.mark.parametrize("ends", ["at-now", "a-minute-later"])
@pytest.mark.parametrize("path", ["poll", "job"])
def test_eko503_qa_fix2_a_visit_ending_exactly_now_is_not_planned_under_the_lock(
    mirror: Mirror, path: str, ends: str
) -> None:
    """After the poll or the job has read the visit as Planned, its end becomes exactly the
    application's instant. The locked write judges `ends_at > now` and refuses a Google move: the
    visit is as the plant left it, nothing is awaiting, nothing is written to the calendar (kills
    M-EKO-5-03-58, `>=`). Contrast, the end one minute after now: the move is taken. On the job
    path the hook fires inside `read_event`, after the job's own Planned read of the visit."""
    rep = mirror.login(REP_A, ["rep"])
    mirror.link(rep, GRANT)
    visit_id, event_id = mirrored(mirror, rep)
    if path == "job":
        mirror.clock.advance(minutes=1)
        edit(rep, visit_id, start=("2026-11-30", "12:00"), end=("2026-11-30", "13:00"))
    now = mirror.clock.now()
    mirror.calendar.edit(
        GRANT, event_id, start=MOVED_START, end=MOVED_END, at=now + timedelta(seconds=1)
    )
    end = now if ends == "at-now" else now + timedelta(minutes=1)
    left: dict[str, str] = {}

    def meanwhile() -> None:
        mirror.pg.rows(
            "UPDATE visit SET starts_at = %s, ends_at = %s WHERE id = %s RETURNING id",
            (end - timedelta(hours=1), end, visit_id),
        )
        left["row"] = visit_row(mirror, visit_id)
        mirror.calendar.forget()

    provider: Any = mirror.app.state.calendar_provider
    if path == "poll":
        poll(mirror, During(provider, "list_events", meanwhile))
    else:
        mirror.run(During(provider, "read_event", meanwhile))

    assert left, "the plant never ran"
    if path == "job":
        # Handled as today: refused under the lock, the job is retried (one attempt counted) and
        # stays queued; taken, the job is done and gone.
        left_jobs = [(j["kind"], j["attempts"]) for j in jobs_of(mirror.pg, visit_id)]
        assert left_jobs == ([("update_event", 1)] if ends == "at-now" else [])
    if ends == "a-minute-later":
        assert stored_times(mirror, visit_id)[0].isoformat() == MOVED_UTC
        return
    assert visit_row(mirror, visit_id) == left["row"]
    assert awaiting(mirror, visit_id) is False
    assert mirror.calendar.writes() == []


# M-EKO-5-03-59: the poll's write-back of a time a Held visit cannot hold -----------------------


@pytest.mark.parametrize("held", [True, False], ids=["held", "one-second-before-the-end"])
def test_eko503_qa_fix2_the_poll_queues_no_write_back_for_a_held_visit(
    mirror: Mirror, held: bool
) -> None:
    """Google turns a visit's event into an all-day one, a time the visit cannot hold. For a Held
    visit the poll queues nothing, observed before any job pass (kills M-EKO-5-03-59; the job's
    own guard ends such a job unsent). Contrast, one second before the end the poll queues exactly
    one update."""
    rep = mirror.login(REP_A, ["rep"])
    mirror.link(rep, GRANT)
    visit_id, event_id = mirrored(mirror, rep)
    ends = stored_times(mirror, visit_id)[1]
    mirror.clock.at = ends if held else ends - timedelta(seconds=1)
    mirror.calendar.edit(GRANT, event_id, **ALL_DAY, at=mirror.clock.now() + timedelta(seconds=1))
    mirror.calendar.forget()
    before = visit_row(mirror, visit_id)

    poll(mirror)

    if held:
        assert jobs_of(mirror.pg, visit_id) == []
        assert queue_rows(mirror) == []
    else:
        assert [job["kind"] for job in jobs_of(mirror.pg, visit_id)] == ["update_event"]
    assert visit_row(mirror, visit_id) == before
