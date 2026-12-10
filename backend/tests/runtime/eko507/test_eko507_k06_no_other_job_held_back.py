"""EKO-5-07 K-06 (ADR-0006 *Background work*; the EKO-5-07 addendum draft, section 1): a job
retried on `403 accessNotConfigured` holds back no other visit's jobs and no other owner's jobs;
only its own visit's later jobs wait, in order.

Claim-order fairness between due retries and first attempts (#354 Q-01) is not claimed. Runtime,
on real PostgreSQL 18, the OIDC stub and the Google test double; every value is synthetic.
"""

from datetime import datetime

import pytest

from tests.runtime.eko301.conftest import REP_A, REP_B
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
from tests.support import google_double as gd

pytestmark = pytest.mark.runtime

GRANT_A = "rt-eko507-k06-rep-a"
GRANT_B = "rt-eko507-k06-rep-b"


def due_at(mirror: Mirror, visit_id: str) -> list[datetime]:
    return [datetime.fromisoformat(j["due_at"]) for j in jobs_of(mirror.pg, visit_id)]


def test_eko507_k06_a_retrying_job_holds_back_no_other_visit_or_owner(mirror: Mirror) -> None:
    rep_a = mirror.login(REP_A, ["rep"])
    mirror.link(rep_a, GRANT_A)
    rep_b = mirror.login(REP_B, ["rep"])
    mirror.link(rep_b, GRANT_B)
    customer_a = make_customer(rep_a)
    mirror.calendar.script["insert"] = [gd.ACCESS_NOT_CONFIGURED]
    v1 = plan(rep_a, customer_a)
    mirror.run()
    [v1_job] = jobs_of(mirror.pg, v1)
    v1_due = due_at(mirror, v1)

    v2 = plan(rep_a, customer_a, start=("2026-12-01", "10:00"), end=("2026-12-01", "11:00"))
    v3 = plan(rep_b, make_customer(rep_b, "Gospodarstwo Testowe 507 B"))
    mirror.clock.advance(seconds=10)
    mirror.run()

    assert list(mirror.calendar.live(GRANT_A)) == [event_id_of(mirror.pg, v2)]
    assert list(mirror.calendar.live(GRANT_B)) == [event_id_of(mirror.pg, v3)]
    assert (stored_flag(mirror.pg, v2), stored_flag(mirror.pg, v3)) == (False, False)
    assert [j["id"] for j in jobs_of(mirror.pg, v1)] == [v1_job["id"]]
    assert due_at(mirror, v1) == v1_due
    assert (record(mirror.pg, v1) or {}).get("state") == "pending"


def test_eko507_k06_contrast_the_same_visits_next_job_waits_in_order(mirror: Mirror) -> None:
    rep = mirror.login(REP_A, ["rep"])
    mirror.link(rep, GRANT_A)
    mirror.calendar.script["insert"] = [gd.ACCESS_NOT_CONFIGURED]
    v1 = plan(rep, make_customer(rep))
    mirror.run()
    event_id = event_id_of(mirror.pg, v1)
    edit(rep, v1, start=("2026-11-30", "12:00"), end=("2026-11-30", "13:00"))
    mirror.clock.advance(seconds=10)
    mirror.run()

    sent = [r for r in mirror.calendar.all() if r.operation != "other"]
    assert len(sent) == 1, "the edit's job was not sent before the create is confirmed"
    assert [j["kind"] for j in jobs_of(mirror.pg, v1)] == ["create_event", "update_event"]

    mirror.clock.advance(seconds=20)
    for _ in range(3):
        mirror.run()
    assert list(mirror.calendar.live(GRANT_A)) == [event_id]
    assert body_of(mirror, GRANT_A, v1)["start"]["dateTime"].startswith("2026-11-30T12:00")
    assert jobs_of(mirror.pg, v1) == []
