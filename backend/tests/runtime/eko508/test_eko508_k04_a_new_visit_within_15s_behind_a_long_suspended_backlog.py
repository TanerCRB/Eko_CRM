"""EKO-5-08 K-04 (b) (ADR-0006-C33; *Change detection* as narrowed by the ADR-0006-C40 draft,
section 4; G-B A): EKO-5-02's R-02 scenario, but rep B's 50 jobs were committed 2 hours before B's
first link. Rep A's new visit, committed after the backlog started, is first attempted no later
than 15 seconds after its commit, and the backlog is worked off within 60 seconds of the link: the
resumed jobs became due at the link, not at their commit.

Contrast: A's visit Y, whose earlier job (its create, answered 429 with `Retry-After: 120`) is
still queued, is edited under the same held slots; Y's update is not attempted within 15 seconds.
The 15 seconds hold for a job that can be claimed, and the per-visit order is not traded for them.

The 2-hour-old commits are set in the job rows: the application's clock is not moved back past the
sessions it issued. Runtime, on real PostgreSQL 18, the OIDC stub and the Google test double, the
real worker on the wall clock and the composition's worker pool; every value is synthetic. The
bound is measured on the test host.
"""

import time

import pytest

from tests.runtime.eko301.conftest import REP_A, REP_B
from tests.runtime.eko502.conftest import Mirror, edit, jobs_of, make_customer, plan
from tests.runtime.eko508.overload import (
    MOVED,
    PLANNED,
    Arrivals,
    _event_id,
    _wait_for,
    pin,
    running_worker,
)
from tests.support import google_double as gd

pytestmark = pytest.mark.runtime

BOUND_SECONDS = 15.0
BACKLOG_BOUND_SECONDS = 60.0
BACKLOG = 50
GRANT_A = "rt-eko508-k04-a"
GRANT_B = "rt-eko508-k04-b"


def test_eko508_k04_a_new_visit_within_15s_behind_a_long_suspended_backlog(
    mirror: Mirror, monkeypatch: pytest.MonkeyPatch
) -> None:
    pin(mirror)
    rep_a = mirror.login(REP_A, ["rep"])
    rep_b = mirror.login(REP_B, ["rep"])
    mirror.link(rep_a, GRANT_A)
    customer_b = make_customer(rep_b, "Gospodarstwo Zaległe 508")
    backlog = []
    for n in range(BACKLOG):
        day, hour = 10 + n // 10, 8 + n % 10
        pin(mirror)
        backlog.append(plan(rep_b, customer_b, start=(f"2026-12-{day:02d}", f"{hour:02d}:00"),
                            end=(f"2026-12-{day:02d}", f"{hour:02d}:30")))  # fmt: skip
    mirror.pg.rows(
        "UPDATE background_job SET created_at = created_at - interval '2 hours', "
        "due_at = due_at - interval '2 hours' WHERE record_id IN "
        "(SELECT id FROM calendar_event WHERE owner_subject = %s) RETURNING id",
        (REP_B,),
    )
    customer_a = make_customer(rep_a)
    mirror.calendar.slow_grants.add(GRANT_B)
    mirror.calendar.slow_seconds = 1.5
    arrivals = Arrivals(mirror.calendar)
    arrivals.start()
    try:
        with running_worker(mirror, monkeypatch):
            mirror.calendar.retry_after = "120"
            mirror.calendar.script["insert"] = [gd.RATE_LIMIT]
            pin(mirror)
            held = plan(rep_a, customer_a, **PLANNED)
            _wait_for(
                lambda: [j["attempts"] for j in jobs_of(mirror.pg, held)] == [1],
                30,
                "Y's create was not answered",
            )
            mirror.calendar.retry_after = None

            pin(mirror)
            mirror.link(rep_b, GRANT_B)  # a first link: all 50 jobs resumed
            linked_at = time.monotonic()
            _wait_for(
                lambda: any(r.grant == GRANT_B for r in mirror.calendar.all("insert")),
                30,
                "the backlog never started",
            )
            pin(mirror)
            new_visit = plan(rep_a, customer_a, **PLANNED)
            planned_at = time.monotonic()
            pin(mirror)
            edit(rep_a, held, **MOVED)
            edited_at = time.monotonic()
            new_event, held_event = _event_id(mirror, new_visit), _event_id(mirror, held)

            deadline = planned_at + BOUND_SECONDS + 10
            while time.monotonic() < deadline and not arrivals.of(new_event):
                time.sleep(0.05)
            while time.monotonic() < edited_at + BOUND_SECONDS + 2:
                time.sleep(0.1)
            _wait_for(
                lambda: len(mirror.calendar.live(GRANT_B)) == BACKLOG,
                linked_at + BACKLOG_BOUND_SECONDS + 30 - time.monotonic(),
                "the backlog was not worked off",
            )
            drained_at = time.monotonic()
            held_requests = arrivals.of(held_event)
    finally:
        arrivals.stop()

    attempted = arrivals.of(new_event)
    assert attempted, "no attempt for the new visit"
    assert attempted[0][0] - planned_at <= BOUND_SECONDS, attempted[0][0] - planned_at
    assert drained_at - linked_at <= BACKLOG_BOUND_SECONDS, drained_at - linked_at
    # Contrast: Y's update waits for Y's create, whose retry is not yet due.
    assert [op for _, op in held_requests] == ["insert"], held_requests
