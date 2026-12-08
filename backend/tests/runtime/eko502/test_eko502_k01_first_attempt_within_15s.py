"""EKO-5-02 K-01, the timing half (VIS-6; ADR-0006 *Change detection*; the addendum draft, section
5, ADR-0006-C33; Q-A6 A; M-EKO-5-02-08): with the real worker running on the wall clock, a visit
job committed just after a pass is first attempted no later than 15 seconds after the commit,
also while a link check, a revocation and another visit's request are each held at the double for
their full timeout.

The worker is `app.worker.run` in a thread, on the test's PostgreSQL, with the Google adapter
pointed at the double. The bound is measured on the test host (K-01 *Foundation*). Runtime, on
real PostgreSQL 18, the OIDC stub and the Google test double; every value is synthetic.
"""

import threading
import time
from datetime import UTC, datetime

import httpx
import pytest

from tests.runtime.eko301.conftest import MANAGER, REP_A, REP_AND_MANAGER, REP_B
from tests.runtime.eko501.conftest import unlink
from tests.runtime.eko502.conftest import ENVIRONMENT, Mirror, calendar_env, make_customer, plan
from tests.support import google_double as gd

pytestmark = pytest.mark.runtime

BOUND_SECONDS = 15.0


def test_eko502_k01_first_attempt_within_15s(
    mirror: Mirror, monkeypatch: pytest.MonkeyPatch
) -> None:
    from app import worker
    from app.integrations.google import Endpoints, GoogleCalendarProvider, http_client

    mirror.clock.at = datetime.now(UTC)
    rep_a = mirror.login(REP_A, ["rep"])
    rep_b = mirror.login(REP_B, ["rep"])
    rep_c = mirror.login(REP_AND_MANAGER, ["rep"])
    third = mirror.login(MANAGER, ["rep", "manager"])
    mirror.link(rep_a, "rt-c33-a")
    mirror.link(rep_b, "rt-c33-b")
    mirror.link(rep_c, "rt-c33-c")
    mirror.link(third, "rt-c33-revoked")
    mirror.double.revoke_mode = gd.SERVER_ERROR
    assert unlink(third).status_code == 200
    mirror.double.revoke_mode = gd.ACCEPT
    # The link check and the revocation are due at once, and each is held for its full timeout.
    mirror.pg.rows("UPDATE calendar_link SET linked_at = now() - interval '1 hour' RETURNING id")
    mirror.pg.rows("UPDATE background_job SET due_at = now() RETURNING id")
    mirror.double.hold_tokens |= {"rt-c33-b", "rt-c33-revoked"}
    mirror.double.hold_seconds = 8.0
    mirror.calendar.hold_grants.add("rt-c33-c")
    mirror.calendar.hang_seconds = 8.0
    plan(rep_c, make_customer(rep_c))
    customer_a = make_customer(rep_a)

    for name, value in {**mirror.pg.app_env(), **calendar_env()}.items():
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
        # The worker is busy: C's visit request is held at the double.
        assert mirror.calendar.holding.wait(20), "the other visit's request was not held"
        time.sleep(0.5)
        planned_at = time.monotonic()
        plan(rep_a, customer_a)
        deadline = planned_at + BOUND_SECONDS + 5
        attempted_at = None
        while time.monotonic() < deadline:
            if any(r.grant == "rt-c33-a" for r in mirror.calendar.all("insert")):
                attempted_at = time.monotonic()
                break
            time.sleep(0.1)
        assert attempted_at is not None, "no attempt within the bound"
        assert attempted_at - planned_at <= BOUND_SECONDS
    finally:
        stop.set()
        mirror.calendar.release.set()
        running.join(30)
        provider_http = getattr(provider, "_http", None)
        if isinstance(provider_http, httpx.Client):
            provider_http.close()
