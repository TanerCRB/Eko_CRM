"""EKO-5-03 K-03 (VIS-5; ADR-0006 *Conflict rule*, *Read before write*, *Change detection*;
ADR-0006-C8, C18): the later change wins on both paths, the polling comparison and an update job's
read-before-write; the application wins a tie; a refused version goes back to the read; and the
application's own write is never taken for a Google change.

The backend clock is fixed; the double's `updated` instant is set per case against the commit of
the application's change (its job's `created_at`). Runtime, on real PostgreSQL 18, the OIDC stub
and the Google test double; every value is synthetic.
"""

from datetime import timedelta
from typing import Any

import pytest

from tests.runtime.eko301.conftest import REP_A
from tests.runtime.eko502.conftest import Mirror, edit, jobs_of, stored_flag
from tests.runtime.eko503.conftest import During, mirrored, poll, stored_times, visit_values, wall
from tests.support import google_double as gd

pytestmark = pytest.mark.runtime

GRANT = "rt-k03-503"
APP_START = wall("2026-11-30T12:00:00+01:00")
GOOGLE_START = wall("2026-11-30T15:00:00+01:00")
GOOGLE_END = wall("2026-11-30T16:00:00+01:00")
APP_UTC = "2026-11-30T11:00:00+00:00"
GOOGLE_UTC = "2026-11-30T14:00:00+00:00"
# Google's instant against the application's change: later, earlier, equal.
OFFSETS = {"google-later": timedelta(seconds=1), "app-later": timedelta(seconds=-1),
           "tie": timedelta(0)}  # fmt: skip
WINNER = {"google-later": "google", "app-later": "app", "tie": "app"}


def linked(mirror: Mirror) -> Any:
    rep = mirror.login(REP_A, ["rep"])
    mirror.link(rep, GRANT)
    return rep


def starts_utc(mirror: Mirror, visit_id: str) -> str:
    return stored_times(mirror, visit_id)[0].isoformat()


def at_google(mirror: Mirror, event_id: str) -> dict[str, str]:
    start: dict[str, str] = mirror.calendar.of(GRANT)[event_id].body["start"]
    return start


@pytest.mark.parametrize("first", ["poll", "job"])
@pytest.mark.parametrize("case", sorted(OFFSETS))
def test_eko503_k03_the_later_change_wins_and_a_tie_goes_to_the_application(
    mirror: Mirror, case: str, first: str
) -> None:
    rep = linked(mirror)
    visit_id, event_id = mirrored(mirror, rep)
    mirror.clock.advance(minutes=1)
    committed = mirror.clock.now()
    edit(rep, visit_id, start=("2026-11-30", "12:00"), end=("2026-11-30", "13:00"))
    mirror.calendar.edit(
        GRANT, event_id, start=GOOGLE_START, end=GOOGLE_END, at=committed + OFFSETS[case]
    )
    mirror.clock.advance(minutes=1)

    if first == "poll":
        poll(mirror)
    mirror.run()
    # A later cycle changes nothing either way.
    mirror.clock.advance(minutes=2)
    poll(mirror)
    mirror.run()

    if WINNER[case] == "google":
        assert starts_utc(mirror, visit_id) == GOOGLE_UTC
        assert at_google(mirror, event_id) == GOOGLE_START
    else:
        assert starts_utc(mirror, visit_id) == APP_UTC
        assert at_google(mirror, event_id) == APP_START
    assert jobs_of(mirror.pg, visit_id) == []
    assert stored_flag(mirror.pg, visit_id) is False
    # Moved was already set by the application's own start change (Q-3 adds nothing here).
    assert visit_values(mirror, visit_id)["moved"] is True


def test_eko503_k03_a_refused_version_goes_back_to_the_read(mirror: Mirror) -> None:
    rep = linked(mirror)
    visit_id, event_id = mirrored(mirror, rep)
    mirror.calendar.script["patch"] = [gd.CHANGED_BEFORE_WRITE]
    edit(rep, visit_id, start=("2026-11-30", "12:00"), end=("2026-11-30", "13:00"))

    mirror.run()

    assert [r.operation for r in mirror.calendar.all()][-4:] == ["get", "patch", "get", "patch"]
    assert at_google(mirror, event_id) == APP_START
    assert jobs_of(mirror.pg, visit_id) == []
    assert stored_flag(mirror.pg, visit_id) is False


def own_write_race(mirror: Mirror, genuine: bool) -> tuple[str, str]:
    """An application start change is written; its answer is lost, and the double stamps it U1,
    later than the commit T2 of a second application change; a poll runs before the first job
    records anything. With `genuine`, a Google change at U1 stands in for that own write."""
    rep = linked(mirror)
    visit_id, event_id = mirrored(mirror, rep)
    mirror.clock.advance(minutes=1)
    if not genuine:
        mirror.calendar.script["patch"] = [gd.STORE_AND_DROP]
        mirror.calendar.stamps = [mirror.clock.now() + timedelta(minutes=5)]
    edit(rep, visit_id, start=("2026-11-30", "12:00"), end=("2026-11-30", "13:00"))
    mirror.run()
    if genuine:
        mirror.calendar.edit(
            GRANT, event_id, start=GOOGLE_START, end=GOOGLE_END,
            at=mirror.clock.now() + timedelta(minutes=5),
        )  # fmt: skip
    mirror.clock.advance(minutes=1)
    edit(rep, visit_id, start=("2026-11-30", "13:00"), end=("2026-11-30", "14:00"))
    mirror.clock.advance(minutes=1)
    poll(mirror)
    mirror.clock.advance(minutes=1)
    mirror.run()
    return visit_id, event_id


def test_eko503_k03_the_applications_own_write_is_never_taken_for_a_google_change(
    mirror: Mirror,
) -> None:
    visit_id, event_id = own_write_race(mirror, genuine=False)

    assert starts_utc(mirror, visit_id) == "2026-11-30T12:00:00+00:00"
    assert at_google(mirror, event_id) == wall("2026-11-30T13:00:00+01:00")


def test_eko503_k03_an_own_write_sent_while_the_poll_lists_is_never_taken_for_a_google_change(
    mirror: Mirror,
) -> None:
    """The poll reads the records before the first job sends its update; that update reaches the
    calendar, its answer lost and stamped later than a second application change committed while
    it was in flight, before the poll's list answers (R-01 of the fix round)."""
    rep = linked(mirror)
    visit_id, event_id = mirrored(mirror, rep)
    mirror.clock.advance(minutes=1)
    mirror.calendar.script["patch"] = [gd.STORE_AND_DROP]
    mirror.calendar.stamps = [mirror.clock.now() + timedelta(minutes=5)]
    edit(rep, visit_id, start=("2026-11-30", "12:00"), end=("2026-11-30", "13:00"))

    def first_job_then_second_edit() -> None:
        mirror.run()
        mirror.clock.advance(minutes=1)
        edit(rep, visit_id, start=("2026-11-30", "13:00"), end=("2026-11-30", "14:00"))

    provider = mirror.app.state.calendar_provider
    poll(mirror, During(provider, "list_events", first_job_then_second_edit, before=True))
    mirror.clock.advance(minutes=2)
    mirror.run()

    assert starts_utc(mirror, visit_id) == "2026-11-30T12:00:00+00:00"
    assert at_google(mirror, event_id) == wall("2026-11-30T13:00:00+01:00")
    assert jobs_of(mirror.pg, visit_id) == []


def test_eko503_k03_contrast_a_genuine_google_change_at_the_same_instant_wins(
    mirror: Mirror,
) -> None:
    visit_id, event_id = own_write_race(mirror, genuine=True)

    assert starts_utc(mirror, visit_id) == GOOGLE_UTC
    assert at_google(mirror, event_id) == GOOGLE_START


def test_eko503_k03_edge_an_app_edit_committed_during_the_poll_survives(mirror: Mirror) -> None:
    rep = linked(mirror)
    visit_id, event_id = mirrored(mirror, rep)
    mirror.clock.advance(minutes=1)
    # Google's change is earlier than the application edit that commits while the poll runs.
    mirror.calendar.edit(
        GRANT, event_id, start=GOOGLE_START, end=GOOGLE_END,
        at=mirror.clock.now() - timedelta(seconds=1),
    )  # fmt: skip

    def app_edit() -> None:
        edit(rep, visit_id, start=("2026-11-30", "12:00"), end=("2026-11-30", "13:00"))

    poll(mirror, During(mirror.app.state.calendar_provider, "list_events", app_edit))
    mirror.run()

    assert starts_utc(mirror, visit_id) == APP_UTC
    assert at_google(mirror, event_id) == APP_START


def test_eko503_k03_contrast_without_the_edit_the_same_google_change_is_applied(
    mirror: Mirror,
) -> None:
    rep = linked(mirror)
    visit_id, event_id = mirrored(mirror, rep)
    mirror.clock.advance(minutes=1)
    mirror.calendar.edit(
        GRANT, event_id, start=GOOGLE_START, end=GOOGLE_END,
        at=mirror.clock.now() - timedelta(seconds=1),
    )  # fmt: skip

    poll(mirror)
    mirror.run()

    assert starts_utc(mirror, visit_id) == GOOGLE_UTC
    assert at_google(mirror, event_id) == GOOGLE_START
