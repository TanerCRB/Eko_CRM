"""EKO-5-02 carriers: EKO-5-01's (the shipped `create_app()` on real PostgreSQL 18, the local OIDC
stub, a real session per synthetic staff member, the application's clock the test's, and the
Google test double), bound here by name, with the double's Calendar endpoints (one primary
calendar per grant, every request captured), the worker's visit-job pass on the test's clock, and
readers of the event record, flag and job rows. Every value is synthetic (ADR-0005).

The application is built by `create_app()`; only the adapter's endpoint addresses are pointed at
the double afterwards. The visit-job pass is the worker's own (`app.services.calendar_sync`),
built as `app/worker.py` builds it, on the application's database, provider and token key; before
it exists the pass does nothing and the tests fail on their own assertions.
"""

import base64
import importlib.util
import json
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

import httpx
import pytest
from fastapi import FastAPI

from tests.runtime.eko201.conftest import AppFactory, Browser, FakeClock
from tests.runtime.eko301.conftest import Crm
from tests.runtime.eko401.conftest import planned, visit_body, visit_url
from tests.runtime.eko501 import conftest as eko501
from tests.support import google_double as gd
from tests.support import oidc_stub
from tests.support.pg_instance import Postgres

pg = eko501.pg
clean = eko501.clean
stub = eko501.stub
clock = eko501.clock
make_app = eko501.make_app
browser_for = eko501.browser_for
clean_customers = eko501.clean_customers
clean_links = eko501.clean_links
double = eko501.double

ENVIRONMENT = "eko502-test"
TOKEN_KEY = eko501.TOKEN_KEY
CUSTOMERS = "/api/customers"
# A customer every field of which the event may carry, and the ones it never may (K-03).
PHONE = "+48600100200"
OTHER_PHONE = "+48600999888"


def calendar_env(**overrides: str) -> dict[str, str]:
    return eko501.calendar_env(APP_CALENDAR_ENVIRONMENT_ID=ENVIRONMENT, **overrides)


def point_at(app: FastAPI, double: gd.Double) -> None:
    """The application's own provider, every endpoint address moved to the double."""
    eko501.point_at(app, double)
    provider = getattr(app.state, "calendar_provider", None)
    if provider is None:
        return
    endpoints = provider.endpoints
    if hasattr(endpoints, "calendar"):
        from dataclasses import replace

        provider.endpoints = replace(endpoints, calendar=double.calendar_endpoint)


def sealer(key: str = TOKEN_KEY) -> Any:
    from app.core.crypto import Sealer

    return Sealer(base64.urlsafe_b64decode(key + "=" * (-len(key) % 4)))


@dataclass
class Mirror:
    """The application, the double and the worker's visit-job pass on the test's clock."""

    crm: Crm
    double: gd.Double
    clock: FakeClock

    @property
    def app(self) -> FastAPI:
        return self.crm.app

    @property
    def pg(self) -> Postgres:
        return self.crm.pg

    @property
    def calendar(self) -> gd.Calendar:
        return self.double.calendar

    def login(self, subject: str, roles: list[Any]) -> Browser:
        return self.crm.login(subject, roles)

    def jobs(self, provider: Any = None) -> Any:
        """The worker's visit-job runner, as `app/worker.py` builds it; None before it exists."""
        if importlib.util.find_spec("app.services.calendar_sync") is None:
            return None
        from app.data.calendar_events import CalendarEventStore
        from app.services.calendar_sync import VisitJobs

        database = self.app.state.database
        return VisitJobs(
            CalendarEventStore(database, ENVIRONMENT),
            provider if provider is not None else self.app.state.calendar_provider,
            sealer(),
            ENVIRONMENT,
        )

    def run(self, provider: Any = None) -> float | None:
        """One visit-job pass at the test's instant; None before the runner exists."""
        runner = self.jobs(provider)
        if runner is None:
            return None
        wait: float = runner.run_once(self.clock.now())
        return wait

    def link_answer(self, browser: Browser, grant: str) -> httpx.Response:
        """A whole link through the API: start, the consent at the double, the completion; the
        grant's refresh token chosen by the test."""
        begun = eko501.started(eko501.start(browser))
        code = self.double.issue(begun.challenge, refresh_token=grant)
        return eko501.complete(browser, code, begun.state)

    def link(self, browser: Browser, grant: str) -> None:
        response = self.link_answer(browser, grant)
        assert (response.status_code, response.json()) == (200, eko501.LINKED), response.text


@pytest.fixture
def mirror(
    make_app: AppFactory,
    browser_for: Callable[[FastAPI], Browser],
    stub: oidc_stub.Stub,
    pg: Postgres,
    clock: FakeClock,
    clean_customers: None,
    clean_links: None,
    double: gd.Double,
) -> Mirror:
    app = make_app(**calendar_env())
    app.state.clock = clock
    point_at(app, double)
    return Mirror(Crm(app, pg, stub, browser_for), double, clock)


# Customers and visits through the API ----------------------------------------------------------


def customer_body(name: str = "Gospodarstwo Testowe 502", **fields: Any) -> dict[str, Any]:
    body: dict[str, Any] = {
        "name": name,
        "street": "ul. Polna 5",
        "postal_code": "00-950",
        "town": "Testowo",
        "contacts": [{"kind": "phone", "value": PHONE, "primary": True}],
    }
    body.update(fields)
    return body


def make_customer(browser: Browser, name: str = "Gospodarstwo Testowe 502", **fields: Any) -> str:
    response = browser.send("POST", CUSTOMERS, json=customer_body(name, **fields))
    assert response.status_code == 201, response.text[:500]
    identifier: str = response.json()["id"]
    return identifier


def edit_customer(browser: Browser, customer_id: str, body: dict[str, Any]) -> httpx.Response:
    response = browser.send("PUT", f"{CUSTOMERS}/{customer_id}", json=body)
    assert response.status_code == 200, response.text[:500]
    return response


def archive(browser: Browser, customer_id: str) -> httpx.Response:
    response = browser.send("POST", f"{CUSTOMERS}/{customer_id}/archive")
    assert response.status_code == 200, response.text[:500]
    return response


def restore(browser: Browser, customer_id: str) -> httpx.Response:
    response = browser.send("POST", f"{CUSTOMERS}/{customer_id}/restore")
    assert response.status_code == 200, response.text[:500]
    return response


def plan(browser: Browser, customer_id: str, **fields: Any) -> str:
    identifier: str = planned(browser, visit_body(customer_id, **fields))["id"]
    return identifier


def edit(
    browser: Browser,
    visit_id: str,
    start: tuple[str, str] = ("2026-11-30", "10:00"),
    end: tuple[str, str] = ("2026-11-30", "11:00"),
    **fields: Any,
) -> httpx.Response:
    body = {"start": {"date": start[0], "time": start[1]}, "end": {"date": end[0], "time": end[1]}}
    response = browser.send("PUT", visit_url(visit_id), json={**body, **fields})
    assert response.status_code == 200, response.text[:500]
    return response


def reschedule(
    browser: Browser, visit_id: str, start: tuple[str, str], end: tuple[str, str]
) -> httpx.Response:
    body = {"start": {"date": start[0], "time": start[1]}, "end": {"date": end[0], "time": end[1]}}
    response = browser.send("POST", f"{visit_url(visit_id)}/reschedule", json=body)
    assert response.status_code == 200, response.text[:500]
    return response


def cancel(browser: Browser, visit_id: str) -> httpx.Response:
    response = browser.send("POST", f"{visit_url(visit_id)}/cancel")
    assert response.status_code == 200, response.text[:500]
    return response


def read(browser: Browser, visit_id: str) -> dict[str, Any]:
    response = browser.send("GET", visit_url(visit_id))
    assert response.status_code == 200, response.text[:500]
    shown: dict[str, Any] = response.json()
    return shown


def flag(browser: Browser, visit_id: str) -> Any:
    """The Unsynchronised flag as the visit read answers it; None when the answer has none."""
    return read(browser, visit_id).get("unsynchronised")


# Stored rows -----------------------------------------------------------------------------------


def table_exists(pg: Postgres, table: str) -> bool:
    return pg.rows("SELECT to_regclass(%s)", (table,)) != [(None,)]


def records(pg: Postgres, visit_id: str) -> list[dict[str, Any]]:
    """The event records of a visit, oldest first."""
    if not table_exists(pg, "calendar_event"):
        return []
    rows = pg.rows(
        "SELECT to_jsonb(e)::text FROM calendar_event e WHERE visit_id = %s "
        "ORDER BY created_at, id",
        (visit_id,),
    )
    return [json.loads(row[0]) for row in rows]


def record(pg: Postgres, visit_id: str) -> dict[str, Any] | None:
    found = records(pg, visit_id)
    assert len(found) <= 1, found
    return found[0] if found else None


def event_id_of(pg: Postgres, visit_id: str) -> str:
    found = record(pg, visit_id)
    assert found is not None, "no event record"
    identifier: str = found["event_id"]
    return identifier


def jobs_of(pg: Postgres, visit_id: str) -> list[dict[str, Any]]:
    if not table_exists(pg, "calendar_event"):
        return []
    rows = pg.rows(
        "SELECT to_jsonb(j)::text FROM background_job j JOIN calendar_event e "
        "ON e.id = j.record_id WHERE e.visit_id = %s ORDER BY j.position",
        (visit_id,),
    )
    return [json.loads(row[0]) for row in rows]


def stored_flag(pg: Postgres, visit_id: str) -> bool | None:
    if not table_exists(pg, "visit_calendar_sync"):
        return None
    found = pg.rows(
        "SELECT unsynchronised FROM visit_calendar_sync WHERE visit_id = %s", (visit_id,)
    )
    return bool(found[0][0]) if found else None


def event_of(mirror: Mirror, grant: str, visit_id: str) -> gd.StoredEvent | None:
    found = record(mirror.pg, visit_id)
    if found is None:
        return None
    return mirror.calendar.of(grant).get(found["event_id"])


def body_of(mirror: Mirror, grant: str, visit_id: str) -> dict[str, Any]:
    stored = event_of(mirror, grant, visit_id)
    assert stored is not None, "no event at the double"
    return stored.body


def visit_and_related_rows(pg: Postgres) -> dict[str, list[str]]:
    """The visit, note, action, status-change, customer, contact and transfer rows, as text."""
    tables = (
        "visit", "note", "action", "action_status_change", "customer", "customer_contact",
        "visit_calendar_transfer",
    )  # fmt: skip
    return {t: eko501.rows_of(pg, t) for t in tables}
