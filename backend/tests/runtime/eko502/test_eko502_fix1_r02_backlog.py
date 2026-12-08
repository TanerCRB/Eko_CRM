"""EKO-5-02 fix round 1, R-02 (D-14 on #329; ADR-0006 *Change detection*, ADR-0006-C33; the
addendum draft, section 5): with the real worker running on the composition's worker pool (2
connections, no overflow) and a backlog of 50 due visit jobs of another rep at a slow Google, a
newly committed visit's first attempt starts within 15 seconds of its commit, the backlog is worked
off, and no visit is left flagged while Google answers.

The backlog is a first link (C-3 A): rep B plans 50 visits unlinked, then links, and every
suspended job becomes due at once. Each of B's Calendar requests is answered only after 1.5 s, so
4 jobs at a time in arrival order would leave the new visit waiting about 20 s. The bound is
measured on the test host. Runtime, on real PostgreSQL 18, the OIDC stub and the Google test
double; every value is synthetic.
"""

import threading
import time
from datetime import UTC, datetime

import httpx
import pytest

from tests.runtime.eko301.conftest import REP_A, REP_B
from tests.runtime.eko502.conftest import ENVIRONMENT, Mirror, calendar_env, make_customer, plan
from tests.support import google_double as gd

pytestmark = pytest.mark.runtime

BOUND_SECONDS = 15.0
BACKLOG = 50
GRANT_A = "rt-r02-a"
GRANT_B = "rt-r02-b"
# The composition's worker pool (compose.yaml, `worker`).
WORKER_POOL = {"APP_DB_POOL_SIZE": "2", "APP_DB_MAX_OVERFLOW": "0"}


def test_eko502_r02_a_new_visit_is_first_attempted_within_15s_behind_a_backlog(
    mirror: Mirror, monkeypatch: pytest.MonkeyPatch
) -> None:
    from app import worker
    from app.integrations.google import Endpoints, GoogleCalendarProvider, http_client

    # The worker runs on the wall clock, so the application's does too.
    mirror.clock.at = datetime.now(UTC)
    rep_a = mirror.login(REP_A, ["rep"])
    rep_b = mirror.login(REP_B, ["rep"])
    mirror.link(rep_a, GRANT_A)
    customer_b = make_customer(rep_b, "Gospodarstwo Zaległe 502")
    backlog = [
        plan(
            rep_b,
            customer_b,
            start=(f"2026-12-{10 + n // 10:02d}", f"{8 + n % 10:02d}:00"),
            end=(f"2026-12-{10 + n // 10:02d}", f"{8 + n % 10:02d}:30"),
        )
        for n in range(BACKLOG)
    ]
    customer_a = make_customer(rep_a)
    mirror.calendar.slow_grants.add(GRANT_B)
    mirror.calendar.slow_seconds = 1.5
    mirror.link(rep_b, GRANT_B)  # a first link: all 50 jobs due at once

    for name, value in {**mirror.pg.app_env(), **calendar_env(), **WORKER_POOL}.items():
        monkeypatch.setenv(name, value)
    monkeypatch.setenv("APP_CALENDAR_ENVIRONMENT_ID", ENVIRONMENT)
    provider = GoogleCalendarProvider(
        client_id=gd.CLIENT_ID,
        client_secret=gd.CLIENT_SECRET,
        redirect_uri=None,
        http=http_client(),
        endpoints=Endpoints(
            authorization=mirror.double.authorization_endpoint,
            exchange_endpoint=mirror.double.token_endpoint,
            revocation=mirror.double.revocation_endpoint,
            calendar=mirror.double.calendar_endpoint,
        ),
    )
    stop = threading.Event()
    running = threading.Thread(target=worker.run, args=(stop, None, provider), daemon=True)
    running.start()
    try:
        deadline = time.monotonic() + 30
        while not any(r.grant == GRANT_B for r in mirror.calendar.all("insert")):
            assert time.monotonic() < deadline, "the backlog never started"
            time.sleep(0.1)
        mirror.clock.at = datetime.now(UTC)
        planned_at = time.monotonic()
        new_visit = plan(rep_a, customer_a)
        attempted_at = None
        while time.monotonic() < planned_at + BOUND_SECONDS + 10:
            if any(r.grant == GRANT_A for r in mirror.calendar.all("insert")):
                attempted_at = time.monotonic()
                break
            time.sleep(0.1)
        assert attempted_at is not None, "no attempt for the new visit"
        assert attempted_at - planned_at <= BOUND_SECONDS

        deadline = time.monotonic() + 120
        while len(mirror.calendar.live(GRANT_B)) < BACKLOG:
            assert time.monotonic() < deadline, len(mirror.calendar.live(GRANT_B))
            time.sleep(0.5)
        while time.monotonic() < deadline and mirror.pg.rows(
            "SELECT count(*) FROM background_job WHERE kind <> 'revoke_link'"
        ) != [(0,)]:
            time.sleep(0.5)
    finally:
        stop.set()
        mirror.calendar.release.set()
        running.join(60)
        provider_http = getattr(provider, "_http", None)
        if isinstance(provider_http, httpx.Client):
            provider_http.close()
    assert len(mirror.calendar.live(GRANT_A)) == 1
    flagged = mirror.pg.rows("SELECT visit_id::text FROM visit_calendar_sync WHERE unsynchronised")
    assert flagged == [], f"{len(flagged)} visits flagged, the new one among them: " + str(
        (new_visit,) in flagged
    )
    assert len(backlog) == BACKLOG
