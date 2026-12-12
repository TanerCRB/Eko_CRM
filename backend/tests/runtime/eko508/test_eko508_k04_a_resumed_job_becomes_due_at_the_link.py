"""EKO-5-08 K-04, the reading of "became due" at a first link (G-B A; ADR-0006-C40 draft, section
2), on the application's clock: a job suspended for 2 hours because its owner had no link becomes
due at the link, so it is not yet aged and a newer change is still taken first.

Runtime, on real PostgreSQL 18, the OIDC stub and the Google test double; every value is synthetic.
"""

from datetime import datetime

import pytest

from tests.runtime.eko301.conftest import REP_A, REP_B
from tests.runtime.eko502.conftest import Mirror, jobs_of, make_customer, plan

pytestmark = pytest.mark.runtime

GRANT_A = "rt-eko508-k04-due-a"
GRANT_B = "rt-eko508-k04-due-b"


def test_eko508_k04_a_resumed_job_becomes_due_at_the_link(mirror: Mirror) -> None:
    rep_a = mirror.login(REP_A, ["rep"])
    rep_b = mirror.login(REP_B, ["rep"])
    mirror.link(rep_a, GRANT_A)
    suspended = plan(rep_b, make_customer(rep_b, "Gospodarstwo Zawieszone 508"))
    mirror.clock.advance(hours=2)
    # The sessions issued 2 hours earlier have ended; the same staff log in again.
    rep_a = mirror.login(REP_A, ["rep"])
    rep_b = mirror.login(REP_B, ["rep"])
    mirror.link(rep_b, GRANT_B)
    linked_at = mirror.clock.now()
    mirror.clock.advance(seconds=5)
    newer = plan(rep_a, make_customer(rep_a))

    [job] = jobs_of(mirror.pg, suspended)
    assert datetime.fromisoformat(job["due_at"]) == linked_at
    store = mirror.jobs()._store
    first = store.claim(mirror.clock.now())
    assert first is not None and str(first.id) == jobs_of(mirror.pg, newer)[0]["id"]
