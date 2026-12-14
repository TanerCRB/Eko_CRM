"""EKO-5-03 K-04 (VIS-11; ADR-0006 *Change detection*, *Answers that end a job*, *No second event*;
C16, C19, C24): only a read Google answered "deleted or absent" under a working link puts a Planned
visit into Awaiting decision; a failed or refused read changes nothing and the next cycle reads
again; an event the application deleted, a Cancelled visit and an unconfirmed create never count.

Runtime, on real PostgreSQL 18, the OIDC stub and the Google test double; every value is synthetic.
"""

from typing import Any

import pytest

from tests.runtime.eko301.conftest import REP_A
from tests.runtime.eko502.conftest import (
    ENVIRONMENT,
    Mirror,
    cancel,
    edit,
    event_id_of,
    jobs_of,
    make_customer,
    plan,
    record,
)
from tests.runtime.eko503.conftest import (
    ENVIRONMENT_KEY,
    awaiting,
    mirrored,
    poll,
    state_of,
    visit_row,
    wall,
)
from tests.support import google_double as gd

pytestmark = pytest.mark.runtime

GRANT = "rt-k04-503"


def linked(mirror: Mirror) -> Any:
    rep = mirror.login(REP_A, ["rep"])
    mirror.link(rep, GRANT)
    return rep


def gone(mirror: Mirror, case: str, event_id: str) -> None:
    if case == "removed-404":
        mirror.calendar.remove(GRANT, event_id)
    elif case == "cancelled":
        mirror.calendar.cancel(GRANT, event_id)
    elif case == "read-410":
        mirror.calendar.remove(GRANT, event_id)
        mirror.calendar.script["get"] = [gd.GONE]
    elif case == "moved-to-another-calendar":
        stored = mirror.calendar.of(GRANT).pop(event_id)
        mirror.calendar.of("rt-k04-503-elsewhere")[event_id] = stored
    else:
        raise AssertionError(case)


GONE_CASES = ("removed-404", "cancelled", "read-410", "moved-to-another-calendar")


@pytest.mark.parametrize("case", GONE_CASES)
def test_eko503_k04_absent_from_the_list_and_read_gone_gives_awaiting_decision(
    mirror: Mirror, case: str
) -> None:
    rep = linked(mirror)
    visit_id, event_id = mirrored(mirror, rep)
    gone(mirror, case, event_id)
    mirror.calendar.forget()

    poll(mirror)

    assert len(mirror.calendar.direct_reads(event_id)) == 1
    assert state_of(rep, visit_id) == "awaiting_decision"
    assert awaiting(mirror, visit_id) is True
    found = record(mirror.pg, visit_id)
    assert found is not None and found["state"] == "deleted"
    assert mirror.calendar.writes() == []


def test_eko503_k04_a_second_detection_writes_nothing_further(mirror: Mirror) -> None:
    rep = linked(mirror)
    visit_id, event_id = mirrored(mirror, rep)
    mirror.calendar.remove(GRANT, event_id)
    poll(mirror)
    after = visit_row(mirror, visit_id)
    mirror.calendar.forget()
    mirror.clock.advance(minutes=2)

    poll(mirror)

    assert visit_row(mirror, visit_id) == after
    assert mirror.calendar.direct_reads() == []


def test_eko503_k04_an_update_job_whose_read_finds_the_event_gone_gives_awaiting(
    mirror: Mirror,
) -> None:
    rep = linked(mirror)
    visit_id, event_id = mirrored(mirror, rep)
    edit(rep, visit_id, start=("2026-11-30", "12:00"), end=("2026-11-30", "13:00"))
    mirror.calendar.cancel(GRANT, event_id)
    mirror.calendar.forget()

    mirror.run()

    assert state_of(rep, visit_id) == "awaiting_decision"
    assert jobs_of(mirror.pg, visit_id) == []
    assert mirror.calendar.writes() == []


def test_eko503_k04_an_update_answered_gone_is_read_directly_and_gives_awaiting(
    mirror: Mirror,
) -> None:
    rep = linked(mirror)
    visit_id, event_id = mirrored(mirror, rep)
    edit(rep, visit_id, start=("2026-11-30", "12:00"), end=("2026-11-30", "13:00"))
    # The event is deleted between the job's read and its write.
    provider = mirror.app.state.calendar_provider

    class DeletedBeforeWrite:
        def __getattr__(self, name: str) -> Any:
            return getattr(provider, name)

        def update_event(self, *args: Any) -> Any:
            mirror.calendar.remove(GRANT, event_id)
            return provider.update_event(*args)

    mirror.run(DeletedBeforeWrite())

    assert [r.operation for r in mirror.calendar.all()][-3:] == ["get", "patch", "get"]
    assert state_of(rep, visit_id) == "awaiting_decision"
    assert jobs_of(mirror.pg, visit_id) == []


def test_eko503_k04_a_retried_create_answered_exists_for_a_cancelled_event_gives_awaiting(
    mirror: Mirror,
) -> None:
    rep = linked(mirror)
    visit_id = plan(rep, make_customer(rep))
    event_id = event_id_of(mirror.pg, visit_id)
    planted = mirror.calendar.plant(GRANT, event_id, {
        "start": wall("2026-11-30T10:00:00+01:00"), "end": wall("2026-11-30T11:00:00+01:00"),
        "extendedProperties": {"private": {"eko": f"{ENVIRONMENT}:{visit_id}",
                                           ENVIRONMENT_KEY: ENVIRONMENT}},
    })  # fmt: skip
    planted.status = "cancelled"
    before = mirror.calendar.snapshot(GRANT)

    mirror.run()

    assert mirror.calendar.snapshot(GRANT) == before
    assert state_of(rep, visit_id) == "awaiting_decision"
    assert jobs_of(mirror.pg, visit_id) == []
    found = record(mirror.pg, visit_id)
    assert found is not None and found["state"] == "deleted"


FAILURES = {
    "read-500": ("get", gd.SERVER_ERROR),
    "read-429": ("get", gd.RATE_LIMIT),
    "read-403-usage-limit": ("get", gd.RATE_LIMIT_403),
    "read-dropped": ("get", gd.DROP),
    "list-500": ("list", gd.SERVER_ERROR),
    "list-404": ("list", gd.NOT_FOUND),
    "list-dropped": ("list", gd.DROP),
}


@pytest.mark.parametrize("case", sorted(FAILURES))
def test_eko503_k04_a_failed_read_changes_nothing_and_the_next_cycle_reads_again(
    mirror: Mirror, case: str
) -> None:
    rep = linked(mirror)
    visit_id, event_id = mirrored(mirror, rep)
    mirror.calendar.remove(GRANT, event_id)
    operation, mode = FAILURES[case]
    mirror.calendar.modes[operation] = mode
    before = visit_row(mirror, visit_id)
    held = record(mirror.pg, visit_id)

    poll(mirror)

    assert visit_row(mirror, visit_id) == before
    assert record(mirror.pg, visit_id) == held
    assert state_of(rep, visit_id) == "planned"
    # Contrast (i): the same read answered "absent" under the working link counts.
    mirror.calendar.modes[operation] = gd.ACCEPT
    mirror.clock.advance(minutes=2)
    poll(mirror)
    assert state_of(rep, visit_id) == "awaiting_decision"


def test_eko503_k04_edge_a_read_that_hangs_changes_nothing(mirror: Mirror) -> None:
    rep = linked(mirror)
    visit_id, event_id = mirrored(mirror, rep)
    mirror.calendar.remove(GRANT, event_id)
    mirror.calendar.modes["get"] = gd.HANG
    mirror.calendar.hang_seconds = 7.0
    before = visit_row(mirror, visit_id)

    poll(mirror)

    assert visit_row(mirror, visit_id) == before
    assert state_of(rep, visit_id) == "planned"


def test_eko503_k04_contrast_missing_from_the_list_but_live_on_the_read_is_no_deletion(
    mirror: Mirror,
) -> None:
    rep = linked(mirror)
    visit_id, event_id = mirrored(mirror, rep)
    mirror.calendar.of(GRANT)[event_id].body["extendedProperties"]["private"].pop(ENVIRONMENT_KEY)
    before = visit_row(mirror, visit_id)

    poll(mirror)

    assert len(mirror.calendar.direct_reads(event_id)) == 1
    assert visit_row(mirror, visit_id) == before
    assert state_of(rep, visit_id) == "planned"


def test_eko503_k04_an_event_the_application_deleted_never_counts(mirror: Mirror) -> None:
    rep = linked(mirror)
    visit_id, event_id = mirrored(mirror, rep)
    cancel(rep, visit_id)
    mirror.run()
    found = record(mirror.pg, visit_id)
    assert found is not None and found["state"] == "deleted"
    before = visit_row(mirror, visit_id)
    mirror.calendar.forget()

    poll(mirror)

    assert visit_row(mirror, visit_id) == before
    assert state_of(rep, visit_id) == "cancelled"
    assert mirror.calendar.direct_reads() == []


def test_eko503_k04_a_cancelled_visit_with_its_deletion_pending_never_counts(
    mirror: Mirror,
) -> None:
    rep = linked(mirror)
    visit_id, event_id = mirrored(mirror, rep)
    cancel(rep, visit_id)
    mirror.calendar.remove(GRANT, event_id)
    before = visit_row(mirror, visit_id)
    mirror.calendar.forget()

    poll(mirror)

    assert visit_row(mirror, visit_id) == before
    assert mirror.calendar.direct_reads() == []
    assert state_of(rep, visit_id) == "cancelled"
    # The deletion still runs and counts the absent event as done.
    mirror.run()
    assert jobs_of(mirror.pg, visit_id) == []
    assert state_of(rep, visit_id) == "cancelled"


def test_eko503_k04_an_unconfirmed_create_is_never_read_directly(mirror: Mirror) -> None:
    rep = linked(mirror)
    mirror.calendar.modes["insert"] = gd.SERVER_ERROR
    visit_id = plan(rep, make_customer(rep))
    mirror.run()
    found = record(mirror.pg, visit_id)
    assert found is not None and found["state"] == "pending"
    before = visit_row(mirror, visit_id)
    # The link is due a poll, so the claim is judged at a poll that ran (QA's note, fix round).
    mirror.clock.advance(minutes=2)
    mirror.calendar.forget()

    poll(mirror)

    assert mirror.calendar.lists(), "no poll listed the calendar"
    assert mirror.calendar.direct_reads() == []
    assert visit_row(mirror, visit_id) == before
    assert state_of(rep, visit_id) == "planned"
