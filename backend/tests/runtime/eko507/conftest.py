"""EKO-5-07 carriers: EKO-5-02's (the shipped `create_app()` on real PostgreSQL 18, the local OIDC
stub, a real session per synthetic staff member, the application's clock the test's, the Google
test double with its Calendar endpoints, and the worker's visit-job pass), bound here by name, with
the readers the EKO-5-07 criteria share. Every value is synthetic (ADR-0005).
"""

from datetime import datetime

from tests.runtime.eko502 import conftest as eko502

pg = eko502.pg
clean = eko502.clean
stub = eko502.stub
clock = eko502.clock
make_app = eko502.make_app
browser_for = eko502.browser_for
clean_customers = eko502.clean_customers
clean_links = eko502.clean_links
double = eko502.double
mirror = eko502.mirror

# The ADR-0006 *Retry* cadence after attempts 1..7 (EKO-5-02 K-04's `WAITS`).
WAITS = [30, 60, 120, 240, 480, 900, 900]


def due_after(m: eko502.Mirror, visit_id: str) -> float:
    """Seconds from the test's instant to the visit's one queued job's due time."""
    [job] = eko502.jobs_of(m.pg, visit_id)
    return (datetime.fromisoformat(job["due_at"]) - m.clock.now()).total_seconds()
