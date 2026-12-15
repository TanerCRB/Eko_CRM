"""EKO-5-04 addendum, ADR-0006-C44 (section 2, "Jobs of one visit run one at a time", read per
record): a job left on the `deleted` record runs and sends nothing, also beside the new `pending`
record a reschedule decision writes; the double then receives exactly the new record's create and
nothing naming the deleted event's identifier. Invariant Guardian finding G-01 of round 1.

The update is left the way the application leaves one: a VIS-10 edit of the mirrored visit queues
it, and the poll finds the event deleted before the worker runs it. No application path leaves a
delete job on a `deleted` record of a visit that is not cancelled (a cancel is what queues one, and
a cancelled visit cannot be decided), so that job is written into the queue by the test, as the
worker's own insert writes one.

Runtime, on real PostgreSQL 18, the OIDC stub and the Google test double; every value is synthetic.
"""

import uuid

import pytest

from tests.runtime.eko301.conftest import REP_A
from tests.runtime.eko502.conftest import Mirror, edit, make_customer, plan, records
from tests.runtime.eko503.conftest import awaiting, poll
from tests.runtime.eko504.conftest import decide_reschedule, drain, linked, requests_naming
from tests.support.pg_instance import Postgres

pytestmark = pytest.mark.runtime

GRANT = "rt-c44-504"


def jobs_on(pg: Postgres, record_id: str) -> list[str]:
    return [str(kind) for (kind,) in pg.rows(
        "SELECT kind FROM background_job WHERE record_id = %s ORDER BY position", (record_id,)
    )]  # fmt: skip


def leave_delete_job(mirror: Mirror, record_id: str) -> None:
    with mirror.pg.connect() as connection:
        connection.execute(
            "INSERT INTO background_job (id, kind, record_id, attempts, due_at, created_at, "
            "position) SELECT %s, 'delete_event', %s, 0, %s, %s, "
            "COALESCE(MAX(position), 0) + 1 FROM background_job WHERE record_id = %s",
            (uuid.uuid4(), record_id, mirror.clock.now(), mirror.clock.now(), record_id),
        )


@pytest.mark.parametrize("left", ["update_event", "delete_event"])
def test_eko504_c44_a_job_left_on_the_deleted_record_sends_nothing_beside_the_new_create(
    mirror: Mirror, left: str
) -> None:
    rep = linked(mirror, REP_A, ["rep"], GRANT)
    visit_id = plan(rep, make_customer(rep))
    mirror.run()
    [first] = records(mirror.pg, visit_id)
    assert first["state"] == "confirmed", first
    old_id = str(first["event_id"])
    if left == "update_event":
        edit(rep, visit_id, ("2026-11-30", "10:30"), ("2026-11-30", "11:30"))
    mirror.clock.advance(minutes=2)
    mirror.calendar.remove(GRANT, old_id)
    poll(mirror)
    assert awaiting(mirror, visit_id) is True
    if left == "delete_event":
        leave_delete_job(mirror, first["id"])
    assert jobs_on(mirror.pg, first["id"]) == [left]
    mirror.calendar.forget()

    response = decide_reschedule(rep, visit_id)
    assert response.status_code == 200, response.text[:300]
    [_, pending] = records(mirror.pg, visit_id)
    assert pending["state"] == "pending"
    drain(mirror)

    assert requests_naming(mirror.calendar, old_id) == []
    [insert] = mirror.calendar.all("insert")
    assert mirror.calendar.writes() == [insert]
    assert insert.body["id"] == pending["event_id"] != old_id
    assert jobs_on(mirror.pg, first["id"]) == []
    deleted, created = records(mirror.pg, visit_id)
    assert (deleted["event_id"], deleted["state"]) == (old_id, "deleted")
    assert (created["event_id"], created["state"]) == (pending["event_id"], "confirmed")
