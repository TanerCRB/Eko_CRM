"""EKO-5-03 carriers: EKO-5-02's (the shipped `create_app()` on real PostgreSQL 18, the local OIDC
stub, a real session per synthetic staff member, the application's clock the test's, the Google
test double with one primary calendar per grant, and the worker's visit-job pass), bound here by
name, with the worker's calendar poll on the test's clock, the page-open request, and readers of
the visit row and the queue. Every value is synthetic (ADR-0005).

The poll is the worker's own (`app.services.calendar_poll`), built as `app/worker.py` builds it,
on the application's database, provider and token key; before it exists the poll does nothing and
the tests fail on their own assertions.
"""

import importlib.util
import json
from collections.abc import Callable
from datetime import datetime
from typing import Any

import httpx

from tests.runtime.eko201.conftest import Browser
from tests.runtime.eko301.conftest import REP_B
from tests.runtime.eko502 import conftest as eko502
from tests.runtime.eko502.conftest import ENVIRONMENT, Mirror, make_customer, plan, record
from tests.support import google_double as gd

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

# The second private property every event carries since EKO-5-03 (Q-A1 A): this environment's
# identifier alone, the value polling's list filters on.
ENVIRONMENT_KEY = "eko_env"
LINK = "/api/calendar-link"
READ = f"{LINK}/read"
ZONE = "Europe/Warsaw"
# What a list request may never ask Google for (ADR-0006 *What is read back*, K-01).
NEVER_LISTED = ("summary", "location", "description", "attendees", "creator", "organizer")


def polls(mirror: Mirror, provider: Any = None) -> Any:
    """The worker's calendar poll, as `app/worker.py` builds it; None before it exists."""
    if importlib.util.find_spec("app.services.calendar_poll") is None:
        return None
    from app.data.calendar_events import CalendarEventStore
    from app.data.calendar_links import CalendarLinkStore
    from app.services.calendar_poll import CalendarPolls

    database = mirror.app.state.database
    return CalendarPolls(
        CalendarLinkStore(database),
        CalendarEventStore(database, ENVIRONMENT),
        provider if provider is not None else mirror.app.state.calendar_provider,
        eko502.sealer(),
        ENVIRONMENT,
    )


def poll(mirror: Mirror, provider: Any = None, runner: Any = None) -> float | None:
    """One poll pass at the test's instant; None before the poll exists."""
    chosen = runner if runner is not None else polls(mirror, provider)
    if chosen is None:
        return None
    wait: float = chosen.run_once(mirror.clock.now())
    return wait


def wall(iso: str) -> dict[str, str]:
    return {"dateTime": iso, "timeZone": ZONE}


def day(value: str) -> dict[str, str]:
    return {"date": value}


def mirrored(
    mirror: Mirror,
    rep: Browser,
    start: tuple[str, str] = ("2026-11-30", "10:00"),
    end: tuple[str, str] = ("2026-11-30", "11:00"),
) -> tuple[str, str]:
    """A visit planned and mirrored into its owner's calendar: the visit, its event's identifier.
    The clock then moves on by the poll interval, so the owner's link is due a poll."""
    visit_id = plan(rep, make_customer(rep), start=start, end=end)
    mirror.run()
    found = record(mirror.pg, visit_id)
    assert found is not None and found["state"] == "confirmed", found
    mirror.clock.advance(minutes=2)
    return visit_id, str(found["event_id"])


def visit_row(mirror: Mirror, visit_id: str) -> str:
    [row] = mirror.pg.rows("SELECT to_jsonb(v)::text FROM visit v WHERE id = %s", (visit_id,))
    return str(row[0])


def visit_values(mirror: Mirror, visit_id: str) -> dict[str, Any]:
    loaded: dict[str, Any] = json.loads(visit_row(mirror, visit_id))
    return loaded


def stored_times(mirror: Mirror, visit_id: str) -> tuple[datetime, datetime]:
    [row] = mirror.pg.rows("SELECT starts_at, ends_at FROM visit WHERE id = %s", (visit_id,))
    return row[0], row[1]


def awaiting(mirror: Mirror, visit_id: str) -> Any:
    """The stored Awaiting-decision column; None while it does not exist."""
    found = mirror.pg.rows(
        "SELECT 1 FROM information_schema.columns WHERE table_name = 'visit' "
        "AND column_name = 'awaiting_decision'"
    )
    if not found:
        return None
    [row] = mirror.pg.rows("SELECT awaiting_decision FROM visit WHERE id = %s", (visit_id,))
    return row[0]


def state_of(browser: Browser, visit_id: str) -> str:
    response = browser.send("GET", f"/api/visits/{visit_id}")
    assert response.status_code == 200, response.text[:300]
    state: str = response.json()["state"]
    return state


def request_read(browser: Browser, **kwargs: Any) -> httpx.Response:
    return browser.send("POST", READ, **{"json": {}, **kwargs})


def link_status(browser: Browser) -> dict[str, Any]:
    response = browser.send("GET", LINK)
    assert response.status_code == 200, response.text[:300]
    found: dict[str, Any] = response.json()
    return found


def plant(mirror: Mirror, visit_id: str, planted: str) -> None:
    """One half of what a reassignment writes, alone, or nothing."""
    if planted == "owner-only":
        mirror.pg.rows(
            "UPDATE visit SET owner_subject = %s WHERE id = %s RETURNING id", (REP_B, visit_id)
        )
    elif planted == "removal-only":
        mirror.pg.rows(
            "INSERT INTO background_job (id, kind, record_id, attempts, due_at, created_at, "
            "position) SELECT gen_random_uuid(), 'delete_event', e.id, 0, %s, %s, "
            "coalesce((SELECT max(j.position) FROM background_job j WHERE j.record_id = e.id), 0) "
            "+ 1 FROM calendar_event e WHERE e.visit_id = %s RETURNING id",
            (mirror.clock.now(), mirror.clock.now(), visit_id),
        )


def queue_rows(mirror: Mirror) -> list[str]:
    return [str(r[0]) for r in mirror.pg.rows(
        "SELECT to_jsonb(j)::text FROM background_job j ORDER BY 1"
    )]  # fmt: skip


def naming(calendar: gd.Calendar, event_id: str) -> list[gd.CalendarRequest]:
    """Every request whose path, query, headers or body names the identifier."""
    return [r for r in calendar.all() if event_id in r.wire()]


class During:
    """The application's provider, with `meanwhile` run once when `operation` is first called:
    after its answer, or with `before` ahead of the call, so the answer already holds it."""

    def __init__(
        self, real: Any, operation: str, meanwhile: Callable[[], None], before: bool = False
    ) -> None:
        self._real = real
        self._operation = operation
        self._meanwhile: Callable[[], None] | None = meanwhile
        self._before = before

    def _once(self) -> None:
        if self._meanwhile is not None:
            action, self._meanwhile = self._meanwhile, None
            action()

    def __getattr__(self, name: str) -> Any:
        found = getattr(self._real, name)
        if name != self._operation:
            return found

        def wrapped(*args: Any, **kwargs: Any) -> Any:
            if self._before:
                self._once()
            answer = found(*args, **kwargs)
            self._once()
            return answer

        return wrapped
