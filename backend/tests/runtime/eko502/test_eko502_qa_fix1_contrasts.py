"""EKO-5-02 QA contrasts for fix round 1 (D-14 on #329).

R-02 has two mechanisms: the claim order (first attempts first, the newest first) and the loop
claiming again as soon as a slot frees. The developer's backlog test measures only a new visit's
first attempt; with the order fixed, a loop that claims once per 5-second poll still meets that
bound, so the re-claim is unguarded there. Here the backlog itself is measured: once a first link
makes 60 suspended jobs due at once, every one of them reaches the calendar within the 1-minute
bound of ADR-0006-C7. Four jobs per 5-second poll would need about 75 seconds.

R-05 has three mechanisms. The developer's claim test loses the link by setting its state and
clearing its token together, so either half of the claim's re-check alone passes it; the real
transitions keep the token (an unlink keeps it for the revocation, an access loss may keep it).
Here only the state changes, and its contrast changes nothing. The per-job catch in the serve loop
has no test of its own: a job that raises is otherwise dropped silently into its future. Here one
job raises inside the real loop and the failure must be logged by type, never by message.

Runtime, on real PostgreSQL 18, the OIDC stub and the Google test double, with the real worker on
the wall clock and the composition's worker pool; every value is synthetic. The bound is measured
on the test host.
"""

import logging
import threading
import time
from datetime import UTC, datetime
from typing import Any

import httpx
import pytest
from sqlalchemy import event

from tests.runtime.eko301.conftest import REP_A, REP_B
from tests.runtime.eko502.conftest import (
    ENVIRONMENT,
    Mirror,
    calendar_env,
    jobs_of,
    make_customer,
    plan,
)
from tests.support import google_double as gd

pytestmark = pytest.mark.runtime

BACKLOG = 60
# ADR-0006-C7: a change reaches the calendar within 1 minute of becoming due.
BOUND_SECONDS = 60.0
GRANT_B = "rt-qa-r02-b"
WORKER_POOL = {"APP_DB_POOL_SIZE": "2", "APP_DB_MAX_OVERFLOW": "0"}


def test_eko502_qa_r02_a_resumed_backlog_reaches_the_calendar_within_a_minute(
    mirror: Mirror, monkeypatch: pytest.MonkeyPatch
) -> None:
    from app import worker
    from app.integrations.google import Endpoints, GoogleCalendarProvider, http_client

    mirror.clock.at = datetime.now(UTC)
    rep_b = mirror.login(REP_B, ["rep"])
    customer_b = make_customer(rep_b, "Gospodarstwo Zaległe QA")
    for n in range(BACKLOG):
        day, hour = 10 + n // 10, 8 + n % 10
        plan(rep_b, customer_b, start=(f"2026-12-{day:02d}", f"{hour:02d}:00"),
             end=(f"2026-12-{day:02d}", f"{hour:02d}:30"))  # fmt: skip
    mirror.calendar.slow_grants.add(GRANT_B)
    mirror.calendar.slow_seconds = 0.2
    mirror.link(rep_b, GRANT_B)  # a first link: every suspended job is due at once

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
    drained_after = None
    try:
        deadline = time.monotonic() + 30
        while not mirror.calendar.all("insert"):
            assert time.monotonic() < deadline, "the backlog never started"
            time.sleep(0.05)
        started = time.monotonic()
        while time.monotonic() < started + BOUND_SECONDS + 30:
            if len(mirror.calendar.live(GRANT_B)) == BACKLOG:
                drained_after = time.monotonic() - started
                break
            time.sleep(0.2)
    finally:
        stop.set()
        running.join(60)
        provider_http = getattr(provider, "_http", None)
        if isinstance(provider_http, httpx.Client):
            provider_http.close()

    assert drained_after is not None, len(mirror.calendar.live(GRANT_B))
    assert drained_after <= BOUND_SECONDS, drained_after


GRANT_A = "rt-qa-r05-a"
# The claim's second statement: the owner's link read by the job's event record.
CLAIMS_LINK = "FROM calendar_event JOIN calendar_link"


@pytest.mark.parametrize(("state", "taken"), [("unlinked", False), ("access_lost", False),
                                              ("linked", True)])  # fmt: skip
def test_eko502_qa_r05_a_link_state_changed_between_the_claims_statements(
    mirror: Mirror, state: str, taken: bool
) -> None:
    """Only the state changes, the token stays, as an unlink and a kept access loss leave it;
    the contrast `linked` changes nothing and the job is taken."""
    rep = mirror.login(REP_A, ["rep"])
    mirror.link(rep, GRANT_A)
    visit_id = plan(rep, make_customer(rep))
    engine = mirror.app.state.database.engine
    changed: list[bool] = []

    def change_the_state(conn: Any, cursor: Any, statement: str, *rest: Any) -> None:
        if CLAIMS_LINK in statement and not changed:
            changed.append(True)
            mirror.pg.rows(
                "UPDATE calendar_link SET state = %s WHERE owner_subject = %s RETURNING token",
                (state, REP_A),
            )

    event.listen(engine, "before_cursor_execute", change_the_state)
    try:
        claimed = mirror.jobs()._store.claim(mirror.clock.now())
    finally:
        event.remove(engine, "before_cursor_execute", change_the_state)
    assert changed, "the claim's second statement was never reached"
    assert mirror.pg.rows(
        "SELECT token IS NOT NULL FROM calendar_link WHERE owner_subject = %s", (REP_A,)
    ) == [(True,)]
    [job] = jobs_of(mirror.pg, visit_id)
    leased = datetime.fromisoformat(job["due_at"]) > mirror.clock.now()
    assert (claimed is not None, leased) == (taken, taken)


def test_eko502_qa_r05_a_job_that_raises_in_the_serve_loop_is_logged_by_type(
    mirror: Mirror, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.INFO, logger="app.services.calendar_sync")
    rep = mirror.login(REP_A, ["rep"])
    mirror.link(rep, GRANT_A)
    runner = mirror.jobs()
    raised: list[str] = []

    def run_failing(job: Any, now: datetime) -> None:
        raised.append(str(job.id))
        raise RuntimeError("synthetic-qa-job-failure")

    monkeypatch.setattr(runner, "_run", run_failing)
    monkeypatch.setattr("app.services.calendar_sync.POLL_SECONDS", 0.5)
    plan(rep, make_customer(rep))
    stop = threading.Event()
    loop = threading.Thread(target=runner.serve, args=(stop, mirror.clock), daemon=True)
    loop.start()
    try:
        deadline = time.monotonic() + 20
        while time.monotonic() < deadline and not raised:
            time.sleep(0.1)
        time.sleep(1.0)
    finally:
        stop.set()
        loop.join(30)
    assert raised, "the job was never run"
    failed = [
        r for r in caplog.records
        if r.name == "app.services.calendar_sync"
        and r.exc_info and r.exc_info[0] is RuntimeError and raised[0] in r.getMessage()
    ]  # fmt: skip
    assert failed, "the job's failure was not logged"
    assert all("synthetic-qa-job-failure" not in r.getMessage() for r in caplog.records)
