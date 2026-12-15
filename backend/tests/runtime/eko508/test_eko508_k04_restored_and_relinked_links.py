"""EKO-5-08 K-04, the reading of "became due" on the two other ways a link is written (G-B A;
ADR-0006-C40 draft, sections 2 and 4; reviewer finding R-01), on the application's clock:

- a link lost because its token did not open, restored by the worker once the key opens it again:
  its owner's jobs, suspended while it was lost, become due at the restore, so a newer change is
  still taken first;
- a relink by an owner whose link already works: their jobs were never suspended, so a job already
  due keeps the instant it became due; a job due later is still moved to the link, as before.

Runtime, on real PostgreSQL 18, the OIDC stub and the Google test double; every value is synthetic.
"""

from datetime import datetime, timedelta

import pytest

from tests.runtime.eko301.conftest import REP_A, REP_B
from tests.runtime.eko501.conftest import OTHER_KEY, TOKEN_KEY
from tests.runtime.eko502.conftest import ENVIRONMENT, Mirror, jobs_of, make_customer, plan, sealer

pytestmark = pytest.mark.runtime

GRANT_A = "rt-eko508-r01-a"
GRANT_B = "rt-eko508-r01-b"
GRANT_A_AGAIN = "rt-eko508-r01-a-again"


def link_pass(mirror: Mirror, key: str) -> None:
    """One pass of the worker's link jobs at the test's instant, with the token key `key`; since
    EKO-5-03 (Q-7 A) the link check is the worker's calendar poll, so the pass runs it after the
    link jobs, as `app/worker.py` composes them."""
    from app.data.calendar_events import CalendarEventStore
    from app.data.calendar_links import CalendarLinkStore
    from app.services.calendar_link_jobs import LinkJobs
    from app.services.calendar_poll import CalendarPolls

    database = mirror.app.state.database
    provider = mirror.app.state.calendar_provider
    jobs = LinkJobs(CalendarLinkStore(database), provider, sealer(key))
    jobs.run_once(mirror.clock.now())
    polls = CalendarPolls(
        CalendarLinkStore(database),
        CalendarEventStore(database, ENVIRONMENT),
        provider,
        sealer(key),
        ENVIRONMENT,
    )
    polls.run_once(mirror.clock.now())


def link_state(mirror: Mirror, owner: str) -> str:
    [(state,)] = mirror.pg.rows(
        "SELECT state FROM calendar_link WHERE owner_subject = %s", (owner,)
    )
    found: str = state
    return found


def test_eko508_k04_a_restored_link_makes_its_jobs_due_at_the_restore(mirror: Mirror) -> None:
    rep_b = mirror.login(REP_B, ["rep"])
    mirror.link(rep_b, GRANT_B)
    mirror.clock.advance(minutes=3)
    link_pass(mirror, OTHER_KEY)
    assert link_state(mirror, REP_B) == "access_lost"
    suspended = plan(rep_b, make_customer(rep_b, "Gospodarstwo Przywrócone 508"))
    mirror.clock.advance(hours=2)
    # The sessions issued 2 hours earlier have ended; the same staff log in again.
    rep_a = mirror.login(REP_A, ["rep"])
    mirror.link(rep_a, GRANT_A)
    restored_at = mirror.clock.now()
    link_pass(mirror, TOKEN_KEY)
    assert link_state(mirror, REP_B) == "linked"
    mirror.clock.advance(seconds=5)
    newer = plan(rep_a, make_customer(rep_a))

    [job] = jobs_of(mirror.pg, suspended)
    assert datetime.fromisoformat(job["due_at"]) == restored_at
    store = mirror.jobs()._store
    first = store.claim(mirror.clock.now())
    assert first is not None and str(first.id) == jobs_of(mirror.pg, newer)[0]["id"]


def test_eko508_k04_a_relink_of_a_working_link_keeps_its_due_jobs_instants(
    mirror: Mirror,
) -> None:
    rep_a = mirror.login(REP_A, ["rep"])
    mirror.link(rep_a, GRANT_A)
    customer = make_customer(rep_a)
    due = plan(rep_a, customer)
    committed_at = mirror.clock.now()
    scheduled = plan(rep_a, customer, start=("2026-12-01", "10:00"), end=("2026-12-01", "11:00"))
    # A retry scheduled 10 minutes ahead, as a failed first attempt leaves it.
    mirror.pg.rows(
        "UPDATE background_job SET due_at = %s WHERE id = %s RETURNING id",
        (committed_at + timedelta(minutes=10), jobs_of(mirror.pg, scheduled)[0]["id"]),
    )
    mirror.clock.advance(seconds=40)

    mirror.link(rep_a, GRANT_A_AGAIN)
    relinked_at = mirror.clock.now()

    assert link_state(mirror, REP_A) == "linked"
    assert datetime.fromisoformat(jobs_of(mirror.pg, due)[0]["due_at"]) == committed_at
    # Contrast: a job due after the relink is moved to it, as before EKO-5-08.
    assert datetime.fromisoformat(jobs_of(mirror.pg, scheduled)[0]["due_at"]) == relinked_at
