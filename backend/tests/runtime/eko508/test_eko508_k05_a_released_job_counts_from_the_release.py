"""EKO-5-08 K-05, the reading of "became due" behind a visit's earlier job (G-B A; ADR-0006-C40
draft, section 2), on the application's clock: when a visit's create is confirmed, the update
held behind it becomes due at that instant, not at its own commit, so it is not aged at once and a
newer change of another visit is still taken first; bound B for it counts from the release.

Runtime, on real PostgreSQL 18, the OIDC stub and the Google test double; every value is synthetic.
"""

from datetime import datetime

import pytest

from tests.runtime.eko301.conftest import REP_A
from tests.runtime.eko502.conftest import Mirror, edit, jobs_of, make_customer, plan, record
from tests.support import google_double as gd

pytestmark = pytest.mark.runtime

GRANT = "rt-eko508-k05-release"


def test_eko508_k05_a_released_job_counts_from_the_release(mirror: Mirror) -> None:
    rep = mirror.login(REP_A, ["rep"])
    mirror.link(rep, GRANT)
    customer = make_customer(rep)
    visit = plan(rep, customer)
    mirror.calendar.script["insert"] = [gd.SERVER_ERROR]
    mirror.run()  # the create's retry is due 30 s later
    mirror.clock.advance(seconds=5)
    edit(rep, visit, start=("2026-11-30", "12:00"), end=("2026-11-30", "13:00"))
    mirror.clock.advance(seconds=35)
    runner = mirror.jobs()
    create = runner._store.claim(mirror.clock.now())
    assert create is not None and create.kind.name == "CREATE"
    assert str(create.record_id) == (record(mirror.pg, visit) or {})["id"]
    released_at = mirror.clock.now()
    runner._run(create, released_at)

    [update] = jobs_of(mirror.pg, visit)
    assert update["kind"] == "update_event"
    assert datetime.fromisoformat(update["due_at"]) == released_at
    mirror.clock.advance(seconds=0.5)
    other = plan(rep, customer)
    mirror.clock.advance(seconds=0.5)
    taken = runner._store.claim(mirror.clock.now())
    assert taken is not None and str(taken.id) == jobs_of(mirror.pg, other)[0]["id"]
