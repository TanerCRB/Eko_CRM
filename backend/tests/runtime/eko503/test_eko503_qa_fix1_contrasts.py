"""EKO-5-03, QA's contrasts for fix round 1. S-01: the two halves of the condition each by-visit
write judges under the visit's row lock, isolated. R-01: the update job's own record, refreshed
after it marks an update in flight, is what its next read compares against. R-03: the rewrite is
skipped only for a change that took the visit out of Planned.

A reassignment through the API always writes the new owner and the transfer mark together, so
neither half can be removed alone and observed through it: with the owner moved (A to B) both
halves refuse, and with the owner moved back (A to B to A) only the mark does. These cases plant
one half at a time, between the poll's or the job's read and the write, in the window the
reassignment would use; the third case plants nothing and is the contrast, in which the same
calendar change is taken. Runtime, on real PostgreSQL 18, the OIDC stub and the Google test
double; every value is synthetic.
"""

from datetime import timedelta
from typing import Any
from zoneinfo import ZoneInfo

import pytest

from tests.runtime.eko301.conftest import REP_A, REP_B
from tests.runtime.eko502.conftest import ENVIRONMENT, Mirror, edit, jobs_of
from tests.runtime.eko503.conftest import (
    ENVIRONMENT_KEY,
    During,
    awaiting,
    mirrored,
    poll,
    stored_times,
    wall,
)

pytestmark = pytest.mark.runtime

GRANT = "rt-qa-fix1-503"
MOVED_START = wall("2026-11-30T15:00:00+01:00")
MOVED_END = wall("2026-11-30T16:00:00+01:00")
MOVED_UTC = "2026-11-30T14:00:00+00:00"
ZONE_OF_WALL = ZoneInfo(str(MOVED_START["timeZone"]))

ROWS_OF = {
    "visit": "SELECT to_jsonb(t)::text FROM visit t WHERE id = %s",
    "calendar_event": "SELECT to_jsonb(t)::text FROM calendar_event t WHERE visit_id = %s",
    "visit_calendar_transfer":
        "SELECT to_jsonb(t)::text FROM visit_calendar_transfer t WHERE visit_id = %s",
}  # fmt: skip


def rows_of(mirror: Mirror, visit_id: str) -> dict[str, list[str]]:
    return {
        table: sorted(str(r[0]) for r in mirror.pg.rows(query, (visit_id,)))
        for table, query in ROWS_OF.items()
    }


def plant(mirror: Mirror, visit_id: str, planted: str) -> None:
    """One half of what a reassignment writes, alone, or nothing."""
    if planted == "owner-only":
        mirror.pg.rows(
            "UPDATE visit SET owner_subject = %s WHERE id = %s RETURNING id", (REP_B, visit_id)
        )
    elif planted == "mark-only":
        mirror.pg.rows(
            "INSERT INTO visit_calendar_transfer (visit_id, from_owner_subject, reassigned_at)"
            " VALUES (%s, %s, %s) RETURNING visit_id",
            (visit_id, REP_A, mirror.clock.now()),
        )


@pytest.mark.parametrize("planted", ["owner-only", "mark-only", "nothing"])
@pytest.mark.parametrize("change", ["move", "delete"])
@pytest.mark.parametrize("path", ["poll", "job"])
def test_eko503_qa_s01_each_half_of_the_locked_condition_alone_refuses_a_google_change(
    mirror: Mirror, path: str, change: str, planted: str
) -> None:
    """After the poll or the update job has read the visit as its record owner's and unmarked,
    the visit's owner alone changes (no mark), or a transfer mark alone appears (owner unchanged).
    Either one alone keeps A's calendar change from reaching the visit: its rows are byte-equal to
    what the plant left and nothing is written to the calendar. Contrast, nothing planted: the
    same change is taken (the visit moves, or goes into Awaiting decision)."""
    rep = mirror.login(REP_A, ["rep"])
    mirror.link(rep, GRANT)
    mirror.login(REP_B, ["rep"])
    visit_id, event_id = mirrored(mirror, rep)
    if path == "job":
        mirror.clock.advance(minutes=1)
        edit(rep, visit_id, start=("2026-11-30", "12:00"), end=("2026-11-30", "13:00"))
    later = mirror.clock.now() + timedelta(seconds=1)
    if change == "move":
        mirror.calendar.edit(GRANT, event_id, start=MOVED_START, end=MOVED_END, at=later)
    else:
        mirror.calendar.remove(GRANT, event_id)
    left: dict[str, dict[str, list[str]]] = {}

    def meanwhile() -> None:
        plant(mirror, visit_id, planted)
        left["rows"] = rows_of(mirror, visit_id)
        mirror.calendar.forget()

    provider: Any = mirror.app.state.calendar_provider
    if path == "poll":
        poll(mirror, During(provider, "list_events", meanwhile))
    else:
        mirror.run(During(provider, "read_event", meanwhile))

    assert left, "the plant never ran"
    if planted == "nothing":
        if change == "move":
            assert stored_times(mirror, visit_id)[0].isoformat() == MOVED_UTC
        else:
            assert awaiting(mirror, visit_id) is True
        return
    assert rows_of(mirror, visit_id) == left["rows"]
    assert awaiting(mirror, visit_id) is False
    assert mirror.calendar.writes() == []


@pytest.mark.parametrize("meanwhile", ["google-moves-it", "google-touches-it"])
def test_eko503_qa_r01_a_refused_update_meeting_a_later_google_move_takes_it_at_once(
    mirror: Mirror, meanwhile: str
) -> None:
    """The update job reads the event, marks its update in flight and sends it; just before the
    send, a Google move stamped later than the application's change lands, so the version is
    refused. The job's next read takes the move in that same pass: the visit holds Google's time,
    the event keeps it and no job is left (R-01 of the fix round: the job compares against the
    record as it stands after `update_sent`, not as it read it). Contrast, one element changed:
    Google touches the event without moving it; the application's time is written."""
    rep = mirror.login(REP_A, ["rep"])
    mirror.link(rep, GRANT)
    visit_id, event_id = mirrored(mirror, rep)
    mirror.clock.advance(minutes=1)
    edit(rep, visit_id, start=("2026-11-30", "12:00"), end=("2026-11-30", "13:00"))
    later = mirror.clock.now() + timedelta(seconds=1)
    ran: list[str] = []

    def google_writes_first() -> None:
        if meanwhile == "google-moves-it":
            mirror.calendar.edit(GRANT, event_id, start=MOVED_START, end=MOVED_END, at=later)
        else:
            mirror.calendar.edit(GRANT, event_id, at=later)
        ran.append(meanwhile)

    provider: Any = mirror.app.state.calendar_provider
    mirror.run(During(provider, "update_event", google_writes_first, before=True))

    assert ran == [meanwhile]
    assert jobs_of(mirror.pg, visit_id) == []
    start: dict[str, str] = mirror.calendar.of(GRANT)[event_id].body["start"]
    if meanwhile == "google-moves-it":
        assert stored_times(mirror, visit_id)[0].isoformat() == MOVED_UTC
        assert start == MOVED_START
    else:
        assert stored_times(mirror, visit_id)[0].isoformat() == "2026-11-30T11:00:00+00:00"
        assert start == wall("2026-11-30T12:00:00+01:00")


@pytest.mark.parametrize("moved", ["ahead", "into-the-past", "to-end-at-the-poll"])
def test_eko503_qa_r03_a_keyless_event_moved_in_google_is_rewritten_only_while_still_planned(
    mirror: Mirror, moved: str
) -> None:
    """An event written before the environment key, so never listed, is moved in Google. Moved
    ahead, the visit stays Planned: the move is taken and the same pass queues the one rewrite,
    which carries the key and the moved time. Contrast, one element changed: moved to end before
    the poll's instant, or exactly at it, the visit is Held after the move is taken and nothing is
    written (R-03 of the fix round; the no-rewrite guard keys on the applied change's end at or
    before the poll, not on any change)."""
    rep = mirror.login(REP_A, ["rep"])
    mirror.link(rep, GRANT)
    visit_id, event_id = mirrored(mirror, rep)
    stored = mirror.calendar.of(GRANT)[event_id]
    stored.body["extendedProperties"] = {"private": {"eko": f"{ENVIRONMENT}:{visit_id}"}}
    now = mirror.clock.now()
    if moved == "ahead":
        start, end = MOVED_START, MOVED_END
    else:
        # Into the past: ending two hours before the poll; or ending at the poll's instant.
        gap = timedelta(hours=2) if moved == "into-the-past" else timedelta(0)
        ends = (now - gap).astimezone(ZONE_OF_WALL)
        start = wall((ends - timedelta(hours=1)).isoformat())
        end = wall(ends.isoformat())
    mirror.calendar.edit(GRANT, event_id, start=start, end=end, at=now + timedelta(seconds=1))
    mirror.calendar.forget()

    poll(mirror)
    assert len(mirror.calendar.direct_reads(event_id)) == 1
    mirror.run()

    patches = mirror.calendar.all("patch")
    if moved != "ahead":
        assert stored_times(mirror, visit_id)[1] == now - gap
        assert mirror.calendar.writes() == []
        return
    assert stored_times(mirror, visit_id)[0].isoformat() == MOVED_UTC
    [rewrite] = patches
    assert rewrite.body["extendedProperties"]["private"][ENVIRONMENT_KEY] == ENVIRONMENT
    assert rewrite.body["start"] == MOVED_START
