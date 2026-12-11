"""EKO-5-08 K-02, the order the claim takes (ADR-0006-C40 draft, section 3), on the application's
clock: a claimable job that became due 30 seconds ago or more is taken first, the earliest became
due first; the others keep D-14's order (first attempts first, the newest commit first, then
retries, the earliest due first); a job due later is not taken.

The deterministic half of K-02 and K-03: the overload tests measure the bound on the wall clock,
this one fixes the order they rest on. Runtime, on real PostgreSQL 18, the OIDC stub and the Google
test double; every value is synthetic.
"""

import pytest

from tests.runtime.eko301.conftest import REP_A
from tests.runtime.eko502.conftest import Mirror, jobs_of, make_customer, plan
from tests.support import google_double as gd

pytestmark = pytest.mark.runtime

GRANT = "rt-eko508-k02-order"


def test_eko508_k02_the_claim_takes_an_aged_job_first(mirror: Mirror) -> None:
    rep = mirror.login(REP_A, ["rep"])
    mirror.link(rep, GRANT)
    customer = make_customer(rep)
    start = mirror.clock.now()

    def failed_at(offset: float) -> str:
        """A visit whose create failed at `start + offset`: its retry is due 30 s later."""
        mirror.clock.at = start
        mirror.clock.advance(seconds=offset)
        visit = plan(rep, customer)
        mirror.calendar.script["insert"] = [gd.SERVER_ERROR]
        mirror.run()
        assert [j["attempts"] for j in jobs_of(mirror.pg, visit)] == [1]
        return visit

    def committed_at(offset: float) -> str:
        mirror.clock.at = start
        mirror.clock.advance(seconds=offset)
        return plan(rep, customer)

    aged_retry = failed_at(-20)  # due at +10
    fresh_retry = failed_at(-10)  # due at +20
    aged_first = committed_at(0)
    older_fresh_first = committed_at(30.5)
    fresh_first = committed_at(35)
    later = committed_at(70)
    visits = (aged_retry, fresh_retry, aged_first, fresh_first, older_fresh_first, later)
    job_of = {jobs_of(mirror.pg, v)[0]["id"]: v for v in visits}
    mirror.clock.at = start
    mirror.clock.advance(seconds=40)
    store = mirror.jobs()._store

    taken = []
    for _ in range(len(job_of)):
        claimed = store.claim(mirror.clock.now())
        if claimed is None:
            break
        taken.append(job_of[str(claimed.id)])

    # The retry due at +10 is exactly 30 s overdue at +40: "30 seconds ago or more" is aged.
    assert taken == [aged_first, aged_retry, fresh_first, older_fresh_first, fresh_retry], {
        "aged_retry": aged_retry, "fresh_retry": fresh_retry, "aged_first": aged_first,
        "fresh_first": fresh_first, "older_fresh_first": older_fresh_first, "taken": taken,
    }  # fmt: skip
    assert later not in taken
