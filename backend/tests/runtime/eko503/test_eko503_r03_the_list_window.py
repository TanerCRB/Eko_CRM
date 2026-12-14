"""EKO-5-03, R-03 of fix round 1 (the draft addendum's amendments of 2026-12-14, sections 3 and 4;
ADR-0006-C41 as amended): a poll lists only the window of events ending after its own instant less
one day, the same bound on every page; a tracked Planned event outside the window is read directly,
and a change that takes its visit out of Planned is applied without a rewrite, so it is read once
and never again; a Held visit's event is never named.

The clock is fixed and stepped by the test; the double honours `timeMin` (an event's end after
it, exclusive). Runtime, on real PostgreSQL 18, the OIDC stub and the Google test double; every
value is synthetic.
"""

from datetime import UTC, datetime, timedelta
from typing import Any

import pytest

from tests.runtime.eko301.conftest import REP_A
from tests.runtime.eko502.conftest import Mirror
from tests.runtime.eko503.conftest import mirrored, naming, poll, polls, stored_times, wall

pytestmark = pytest.mark.runtime

GRANT = "rt-r03-503"
# The poll's instant: V2's event ended three days earlier; V3's is moved to end two days earlier.
POLL_AT = datetime(2026, 11, 16, 12, 0, tzinfo=UTC)
WINDOW = timedelta(days=1)


def bound(instant: datetime) -> str:
    return (instant - WINDOW).astimezone(UTC).isoformat()


def test_eko503_r03_the_list_reads_a_window_and_an_event_outside_it_is_read_once(
    mirror: Mirror,
) -> None:
    rep: Any = mirror.login(REP_A, ["rep"])
    mirror.link(rep, GRANT)
    v1, e1 = mirrored(mirror, rep, ("2026-12-01", "10:00"), ("2026-12-01", "11:00"))
    v1b, e1b = mirrored(mirror, rep, ("2026-12-02", "10:00"), ("2026-12-02", "11:00"))
    v2, e2 = mirrored(mirror, rep, ("2026-11-13", "10:00"), ("2026-11-13", "11:00"))
    v3, e3 = mirrored(mirror, rep, ("2026-11-20", "10:00"), ("2026-11-20", "11:00"))
    mirror.clock.advance(seconds=(POLL_AT - mirror.clock.now()).total_seconds())
    # V3's event moved in Google to end two days before the poll; still Planned in the app.
    mirror.calendar.edit(
        GRANT, e3, start=wall("2026-11-14T12:00:00+01:00"), end=wall("2026-11-14T13:00:00+01:00")
    )
    mirror.calendar.page_size = 1
    mirror.calendar.forget()
    runner = polls(mirror)

    instants = []
    for _ in range(3):
        instants.append(mirror.clock.now())
        poll(mirror, runner=runner)
        mirror.run()
        mirror.clock.advance(minutes=2)

    # Two pages per poll, every page carrying that poll's own bound; the second poll's differs.
    bounds = [r.params.get("timeMin") for r in mirror.calendar.lists()]
    assert bounds == [[bound(i)] for i in instants for _ in range(2)], bounds
    assert len(mirror.calendar.direct_reads(e3)) == 1
    starts, ends = stored_times(mirror, v3)
    assert (starts.isoformat(), ends.isoformat()) == (
        "2026-11-14T11:00:00+00:00", "2026-11-14T12:00:00+00:00",
    )  # fmt: skip
    assert mirror.calendar.writes() == []
    assert mirror.calendar.direct_reads(e1) == mirror.calendar.direct_reads(e1b) == []
    assert naming(mirror.calendar, e2) == []
    assert v1 != v1b
