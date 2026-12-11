"""The EKO-5-08 overload scenario (G-C A, G-D A): the real worker (`app.worker.run`) on the wall
clock and the composition's worker pool, the application's clock pinned to the wall clock at every
step, and the Google test double slowed per Calendar request so that the worker's throughput is
about 2 jobs per second.

One run, in order:

1. μ is measured: rep A's suspended backlog, resumed at A's first link, is worked off with no other
   inflow; μ is its Calendar requests per second.
2. Rep R's visits get their first insert answered 500 (retried on the 30-second step, due inside
   the window), and visit V's create is answered 429 with `Retry-After: 120` (due after the
   window).
3. The window, W = 60 s: R edits V (an update queued behind V's create), rep C, never linked, plans
   a visit, and rep A commits visits at `rate`·μ.
4. At the window's end plus 60 s, C's visit is read; then C links.
5. The run goes on until every job reached the double, or a deadline.

Every Calendar request is stamped with the monotonic instant a sampler first saw it (every 20 ms).
The result is pure data, kept per process, so the criteria that share one run (K-02, K-03, K-05,
K-06) read the same run in any order. Every value is synthetic.
"""

import logging
import threading
import time
import urllib.parse
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta

import httpx
import pytest

from tests.runtime.eko201.conftest import Browser
from tests.runtime.eko301.conftest import MANAGER, REP_A, REP_AND_MANAGER, REP_B
from tests.runtime.eko502.conftest import (
    ENVIRONMENT,
    Mirror,
    calendar_env,
    edit,
    jobs_of,
    make_customer,
    plan,
    stored_flag,
)
from tests.support import google_double as gd

WINDOW_SECONDS = 60.0
BOUND_SECONDS = 60.0
SLOW_SECONDS = 2.0
PROBE = 24
RETRIES = 3
GRANT_A = "rt-eko508-a"
GRANT_R = "rt-eko508-r"
GRANT_C = "rt-eko508-c"
GRANT_Q = "rt-eko508-q"
# Visits ahead of the wall clock: an ended visit can only be cancelled (`VisitHeld`).
AHEAD = (datetime.now(UTC) + timedelta(days=30)).date().isoformat()
PLANNED = {"start": (AHEAD, "10:00"), "end": (AHEAD, "11:00")}
MOVED = {"start": (AHEAD, "12:00"), "end": (AHEAD, "13:00")}
# The composition's worker pool (compose.yaml, `worker`).
WORKER_POOL = {"APP_DB_POOL_SIZE": "2", "APP_DB_MAX_OVERFLOW": "0"}


def event_id_of_request(request: gd.CalendarRequest) -> str | None:
    if request.operation == "insert":
        chosen = request.body.get("id") if isinstance(request.body, dict) else None
        return chosen if isinstance(chosen, str) else None
    tail = request.path.rsplit("/", 1)[-1]
    return urllib.parse.unquote(tail) or None


class Arrivals:
    """Every Calendar request, stamped with the monotonic instant it was first seen."""

    def __init__(self, calendar: gd.Calendar) -> None:
        self._calendar = calendar
        self._stop = threading.Event()
        self._lock = threading.Lock()
        self.seen: list[tuple[float, str, str | None]] = []
        self._thread = threading.Thread(target=self._sample, daemon=True)

    def _sample(self) -> None:
        taken = 0
        while not self._stop.is_set():
            with self._calendar.lock:
                new = self._calendar.requests[taken:]
            taken += len(new)
            at = time.monotonic()
            with self._lock:
                self.seen.extend((at, r.operation, event_id_of_request(r)) for r in new)
            self._stop.wait(0.02)

    def start(self) -> None:
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        self._thread.join(10)

    def snapshot(self) -> list[tuple[float, str, str | None]]:
        with self._lock:
            return list(self.seen)

    def of(self, event_id: str) -> list[tuple[float, str]]:
        with self._lock:
            return [(at, op) for at, op, found in self.seen if found == event_id]


@dataclass
class Run:
    """What one overload run measured; instants are `time.monotonic()` values."""

    mu: float
    rate: float
    window_start: float
    window_end: float
    # (event identifier, commit instant) of every visit committed in the window, in commit order.
    commits: list[tuple[str, float]]
    # Event identifier -> its requests at the double, (instant, operation), in arrival order.
    requests: dict[str, list[tuple[float, str]]]
    # (event identifier, due instant) of each retry that falls due in the window.
    retries: list[tuple[str, float]]
    v_event: str
    v_create_due: float
    v_update_committed: float
    c_event: str
    c_checked_at: float
    c_requests_at_check: int
    c_jobs_at_check: int
    c_flag_at_check: bool | None
    c_linked_at: float
    notes: dict[str, float] = field(default_factory=dict)

    def first(self, event_id: str, operation: str | None = None) -> float | None:
        found = [at for at, op in self.requests.get(event_id, []) if operation in (None, op)]
        return min(found) if found else None

    def nth(self, event_id: str, operation: str, n: int) -> float | None:
        found = sorted(at for at, op in self.requests.get(event_id, []) if op == operation)
        return found[n] if len(found) > n else None

    def unsent_at(self, instant: float) -> int:
        return sum(
            1 for event_id, _ in self.commits if (self.first(event_id) or float("inf")) > instant
        )


_RUNS: dict[float, Run] = {}


def _wall_to_monotonic(value: datetime) -> float:
    return value.timestamp() - time.time() + time.monotonic()


def _event_id(mirror: Mirror, visit_id: str) -> str:
    rows = mirror.pg.rows("SELECT event_id FROM calendar_event WHERE visit_id = %s", (visit_id,))
    assert len(rows) == 1, rows
    found: str = rows[0][0]
    return found


# While the real worker runs: what a missed deadline reports besides its own text (R-03).
_DIAGNOSES: list[Callable[[], str]] = []
# The outstanding jobs and worker lines a missed deadline names, at most.
DIAGNOSIS_LINES = 200


class _Lines(logging.Handler):
    """The application's log lines while the worker runs; only identifiers and counts (ADR-0005)."""

    def __init__(self) -> None:
        super().__init__(logging.INFO)
        self.lines: list[str] = []

    def emit(self, record: logging.LogRecord) -> None:
        self.lines.append(
            f"{record.created:.3f} {record.levelname} {record.name}: {record.getMessage()}"
        )


def _outstanding(mirror: Mirror) -> str:
    rows = mirror.pg.rows(
        "SELECT id::text, kind, attempts, due_at::text FROM background_job "
        "ORDER BY due_at, id LIMIT %s",
        (DIAGNOSIS_LINES,),
    )
    return "\n".join(f"{i} {kind} attempts={n} due_at={due}" for i, kind, n, due in rows)


def _wait_for(condition: Callable[[], bool], seconds: float, what: str) -> None:
    deadline = time.monotonic() + seconds
    while not condition():
        if time.monotonic() >= deadline:
            raise AssertionError("\n".join([what, *(diagnose() for diagnose in _DIAGNOSES)]))
        time.sleep(0.05)


@contextmanager
def running_worker(mirror: Mirror, monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    """`app.worker.run` in a thread on the composition's worker pool, its adapter at the double."""
    from app import worker
    from app.integrations.google import Endpoints, GoogleCalendarProvider, http_client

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
    lines = _Lines()
    app_logger = logging.getLogger("app")
    level = app_logger.level
    app_logger.addHandler(lines)
    app_logger.setLevel(logging.INFO)

    def diagnose() -> str:
        jobs = _outstanding(mirror)
        log = "\n".join(lines.lines[-DIAGNOSIS_LINES:])
        return (
            f"outstanding jobs (at most {DIAGNOSIS_LINES}):\n{jobs}\n"
            f"worker log (last {DIAGNOSIS_LINES} lines):\n{log}"
        )

    _DIAGNOSES.append(diagnose)
    stop = threading.Event()
    thread = threading.Thread(target=worker.run, args=(stop, None, provider), daemon=True)
    thread.start()
    try:
        yield
    finally:
        _DIAGNOSES.remove(diagnose)
        app_logger.removeHandler(lines)
        app_logger.setLevel(level)
        stop.set()
        mirror.calendar.release.set()
        thread.join(60)
        provider_http = getattr(provider, "_http", None)
        if isinstance(provider_http, httpx.Client):
            provider_http.close()


def pin(mirror: Mirror) -> None:
    """The application's clock at the wall clock's instant, as the worker's is (G-D A)."""
    mirror.clock.at = datetime.now(UTC)


def measure_mu(mirror: Mirror, arrivals: Arrivals, rep: Browser, grant: str) -> float:
    """Rep `rep`'s suspended backlog of `PROBE` visits, resumed at its first link and worked off
    with no other inflow: the Calendar requests per second it took."""
    customer = make_customer(rep, "Gospodarstwo Pomiarowe 508")
    for _ in range(PROBE):
        pin(mirror)
        plan(rep, customer, **PLANNED)
    pin(mirror)
    mirror.link(rep, grant)
    _wait_for(lambda: len(mirror.calendar.live(grant)) == PROBE, 90, "the probe never drained")
    done = time.monotonic()
    probe = [at for at, op, _ in arrivals.snapshot() if op == "insert"]
    return len(probe) / (done - min(probe))


def commit_inflow(
    mirror: Mirror, rep: Browser, customer: str, window_start: float, per_second: float
) -> list[tuple[str, float]]:
    """Rep `rep`'s visits committed at `per_second` (5 % above, so the measured rate is not
    short of it) until the window's end; each visit with the instant its commit returned."""
    committed: list[tuple[str, float]] = []
    window_end = window_start + WINDOW_SECONDS
    pace = per_second * 1.05
    n = 0
    while True:
        target = window_start + n / pace
        if target >= window_end:
            break
        pause = target - time.monotonic()
        if pause > 0:
            time.sleep(pause)
        pin(mirror)
        visit = plan(rep, customer, **PLANNED)
        committed.append((visit, time.monotonic()))
        n += 1
    while time.monotonic() < window_end:
        time.sleep(0.01)
    return committed


def overload(mirror: Mirror, monkeypatch: pytest.MonkeyPatch, rate: float) -> Run:
    """The run at inflow `rate`·μ, once per process and rate."""
    if rate in _RUNS:
        return _RUNS[rate]
    pin(mirror)
    rep_a = mirror.login(REP_A, ["rep"])
    rep_r = mirror.login(REP_B, ["rep"])
    rep_c = mirror.login(REP_AND_MANAGER, ["rep"])
    rep_q = mirror.login(MANAGER, ["rep"])
    customer_a = make_customer(rep_a, "Gospodarstwo Napływowe 508")
    customer_r = make_customer(rep_r, "Gospodarstwo Ponawiane 508")
    customer_c = make_customer(rep_c, "Gospodarstwo Niepołączone 508")
    pin(mirror)
    mirror.link(rep_a, GRANT_A)
    mirror.link(rep_r, GRANT_R)
    mirror.calendar.slow_grants |= {GRANT_A, GRANT_R, GRANT_C, GRANT_Q}
    mirror.calendar.slow_seconds = SLOW_SECONDS
    arrivals = Arrivals(mirror.calendar)
    arrivals.start()
    try:
        with running_worker(mirror, monkeypatch):
            mu = measure_mu(mirror, arrivals, rep_q, GRANT_Q)

            # Retries falling due inside the window: each first insert answered 500.
            mirror.calendar.script["insert"] = [gd.SERVER_ERROR] * RETRIES
            retried = []
            for _ in range(RETRIES):
                pin(mirror)
                retried.append(plan(rep_r, customer_r, **PLANNED))
            _wait_for(
                lambda: all([j["attempts"] for j in jobs_of(mirror.pg, v)] == [1] for v in retried),
                30,
                "the retries' first inserts were not answered",
            )
            retries = [
                (
                    _event_id(mirror, v),
                    _wall_to_monotonic(datetime.fromisoformat(jobs_of(mirror.pg, v)[0]["due_at"])),
                )
                for v in retried
            ]

            # V: its create retried only after the window (Retry-After honoured on a 429).
            mirror.calendar.retry_after = "120"
            mirror.calendar.script["insert"] = [gd.RATE_LIMIT]
            pin(mirror)
            visit_v = plan(rep_r, customer_r, **PLANNED)
            _wait_for(
                lambda: [j["attempts"] for j in jobs_of(mirror.pg, visit_v)] == [1],
                30,
                "V's create was not answered",
            )
            mirror.calendar.retry_after = None
            v_create_due = _wall_to_monotonic(
                datetime.fromisoformat(jobs_of(mirror.pg, visit_v)[0]["due_at"])
            )

            # The window.
            window_start = time.monotonic()
            pin(mirror)
            edit(rep_r, visit_v, **MOVED)
            v_update_committed = time.monotonic()
            pin(mirror)
            visit_c = plan(rep_c, customer_c, **PLANNED)
            committed = commit_inflow(mirror, rep_a, customer_a, window_start, rate * mu)
            window_end = window_start + WINDOW_SECONDS
            inflow = len(committed) / WINDOW_SECONDS

            # Rep C, never linked, at the window's end plus 60 s; then C links.
            c_event = _event_id(mirror, visit_c)
            while time.monotonic() < window_end + BOUND_SECONDS:
                time.sleep(0.1)
            c_checked_at = time.monotonic()
            c_requests = len(arrivals.of(c_event))
            c_jobs = len(jobs_of(mirror.pg, visit_c))
            c_flag = stored_flag(mirror.pg, visit_c)
            pin(mirror)
            mirror.link(rep_c, GRANT_C)
            c_linked_at = time.monotonic()

            events = {v: _event_id(mirror, v) for v, _ in committed}
            v_event = _event_id(mirror, visit_v)
            wanted = [*events.values(), *(e for e, _ in retries), v_event, c_event]

            def all_sent() -> bool:
                return all(arrivals.of(e) for e in wanted) and any(
                    op == "patch" for _, op in arrivals.of(v_event)
                )

            _wait_for(all_sent, 240, "not every job reached the double")
            time.sleep(SLOW_SECONDS + 0.5)
    finally:
        arrivals.stop()
    requests: dict[str, list[tuple[float, str]]] = {}
    for at, op, event_id in arrivals.snapshot():
        if event_id is not None:
            requests.setdefault(event_id, []).append((at, op))
    run = Run(
        mu=mu,
        rate=inflow,
        window_start=window_start,
        window_end=window_end,
        commits=[(events[v], at) for v, at in committed],
        requests=requests,
        retries=retries,
        v_event=v_event,
        v_create_due=v_create_due,
        v_update_committed=v_update_committed,
        c_event=c_event,
        c_checked_at=c_checked_at,
        c_requests_at_check=c_requests,
        c_jobs_at_check=c_jobs,
        c_flag_at_check=c_flag,
        c_linked_at=c_linked_at,
    )
    _RUNS[rate] = run
    return run


def inflow_only(
    mirror: Mirror, monkeypatch: pytest.MonkeyPatch, rate: float
) -> tuple[float, float, int]:
    """Step 1 and rep A's inflow at `rate`·μ for the window, nothing else: μ, the inflow measured,
    and the committed first attempts not yet at the double at the window's end."""
    pin(mirror)
    rep_a = mirror.login(REP_A, ["rep"])
    rep_q = mirror.login(MANAGER, ["rep"])
    customer_a = make_customer(rep_a, "Gospodarstwo Napływowe 508")
    pin(mirror)
    mirror.link(rep_a, GRANT_A)
    mirror.calendar.slow_grants |= {GRANT_A, GRANT_Q}
    mirror.calendar.slow_seconds = SLOW_SECONDS
    arrivals = Arrivals(mirror.calendar)
    arrivals.start()
    try:
        with running_worker(mirror, monkeypatch):
            mu = measure_mu(mirror, arrivals, rep_q, GRANT_Q)
            window_start = time.monotonic()
            committed = commit_inflow(mirror, rep_a, customer_a, window_start, rate * mu)
            window_end = window_start + WINDOW_SECONDS
            events = [_event_id(mirror, v) for v, _ in committed]
            unsent = sum(1 for e in events if all(at > window_end for at, _ in arrivals.of(e)))
    finally:
        arrivals.stop()
    return mu, len(committed) / WINDOW_SECONDS, unsent
