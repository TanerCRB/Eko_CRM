"""EKO-5-07 K-02 (VIS-7; ADR-0006 *Retry* — *No second event* — as narrowed by the EKO-5-07
addendum draft, section 1, C-1 A): once the project works, the same job sends the visit by
itself — same event identifier, one event, record confirmed, flag cleared, with no edit of the
visit and no new job.

Runtime, on real PostgreSQL 18, the OIDC stub and the Google test double; every value is
synthetic.
"""

from typing import Any

import pytest

from tests.runtime.eko301.conftest import REP_A
from tests.runtime.eko502.conftest import (
    Mirror,
    body_of,
    edit,
    event_id_of,
    jobs_of,
    make_customer,
    plan,
    record,
    stored_flag,
)
from tests.runtime.eko507.conftest import WAITS, due_after
from tests.support import google_double as gd

pytestmark = pytest.mark.runtime

GRANT = "rt-eko507-k02-rep-a"


def retrying(mirror: Mirror, failures: int) -> tuple[Any, str, str, str]:
    """A visit whose create was answered `accessNotConfigured` `failures` times; the visit's
    event identifier and the job's id, checked unchanged after every pass."""
    rep = mirror.login(REP_A, ["rep"])
    mirror.link(rep, GRANT)
    mirror.calendar.modes["insert"] = gd.ACCESS_NOT_CONFIGURED
    visit_id = plan(rep, make_customer(rep))
    event_id = event_id_of(mirror.pg, visit_id)
    mirror.run()
    [job] = jobs_of(mirror.pg, visit_id)
    for wait in WAITS[: failures - 1]:
        mirror.clock.advance(seconds=wait)
        mirror.run()
        assert [j["id"] for j in jobs_of(mirror.pg, visit_id)] == [job["id"]]
    assert len(mirror.calendar.all("insert")) == failures
    assert stored_flag(mirror.pg, visit_id) is True
    return rep, visit_id, event_id, job["id"]


@pytest.mark.parametrize("failures", [1, 3])
def test_eko507_k02_retried_create_lands_once_the_api_is_enabled(
    mirror: Mirror, failures: int
) -> None:
    _, visit_id, event_id, _ = retrying(mirror, failures)
    sent_before = len(mirror.calendar.all("insert"))
    mirror.calendar.modes["insert"] = gd.ACCEPT
    mirror.clock.advance(seconds=due_after(mirror, visit_id))

    mirror.run()

    inserts = mirror.calendar.all("insert")[sent_before:]
    assert [r.body["id"] for r in inserts] == [event_id]
    assert list(mirror.calendar.live(GRANT)) == [event_id]
    assert all(r.body["id"] == event_id for r in mirror.calendar.all("insert"))
    assert (record(mirror.pg, visit_id) or {}).get("state") == "confirmed"
    assert stored_flag(mirror.pg, visit_id) is False
    assert jobs_of(mirror.pg, visit_id) == []


def test_eko507_k02_contrast_still_refused_keeps_the_job_on_cadence(mirror: Mirror) -> None:
    _, visit_id, _, job_id = retrying(mirror, 3)
    mirror.clock.advance(seconds=due_after(mirror, visit_id))
    mirror.run()
    assert (record(mirror.pg, visit_id) or {}).get("state") == "pending"
    assert stored_flag(mirror.pg, visit_id) is True
    assert [j["id"] for j in jobs_of(mirror.pg, visit_id)] == [job_id]
    assert due_after(mirror, visit_id) == WAITS[3]


def test_eko507_k02_an_edit_while_retrying_lands_after_the_create(mirror: Mirror) -> None:
    rep, visit_id, event_id, job_id = retrying(mirror, 2)
    edit(rep, visit_id, start=("2026-11-30", "12:00"), end=("2026-11-30", "13:00"))
    jobs = jobs_of(mirror.pg, visit_id)
    assert [j["id"] for j in jobs][0] == job_id
    assert [j["kind"] for j in jobs] == ["create_event", "update_event"]
    mirror.calendar.modes["insert"] = gd.ACCEPT
    mirror.clock.advance(seconds=WAITS[1])

    for _ in range(3):
        mirror.run()

    assert list(mirror.calendar.live(GRANT)) == [event_id]
    assert body_of(mirror, GRANT, visit_id)["start"]["dateTime"].startswith("2026-11-30T12:00")
    assert stored_flag(mirror.pg, visit_id) is False
    assert jobs_of(mirror.pg, visit_id) == []
