"""EKO-5-01 carriers: EKO-4-01's (the shipped `create_app()` on real PostgreSQL 18 and the local
OIDC stub, a real session per synthetic staff member, the application's clock the test's), bound
here by name, with the Google test double (`tests/support/google_double.py`) standing in for
Google's OAuth endpoints, the calls of the four link operations, the worker's job step, and the
readers of the link, link-transaction and job rows. Every value is synthetic (ADR-0005).

The application is built by `create_app()` with the double's client identifier and secret; only
the adapter's endpoint addresses are pointed at the double afterwards, so the redirect URI, the
client credentials and the scope are the ones the application composes. Before the adapter or the
job step exists, the helpers leave the application as built, and the tests fail on their own
assertions (a 404 for an operation that is not served, a link the worker never checked).
"""

import base64
import importlib.util
import subprocess
import urllib.parse
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from typing import Any

import httpx
import pytest
from fastapi import FastAPI
from psycopg import sql

from tests.runtime.eko201.conftest import ORIGIN, AppFactory, Browser, FakeClock
from tests.runtime.eko301.conftest import Crm
from tests.runtime.eko401 import conftest as eko401
from tests.support import google_double as gd
from tests.support import oidc_stub
from tests.support.pg_instance import Postgres

pg = eko401.pg
clean = eko401.clean
stub = eko401.stub
clock = eko401.clock
make_app = eko401.make_app
browser_for = eko401.browser_for
clean_customers = eko401.clean_customers
answer = eko401.answer

LINK = "/api/calendar-link"
START = f"{LINK}/start"
COMPLETE = f"{LINK}/complete"
CALLBACK = "/google-link/callback"
REDIRECT_URI = f"{ORIGIN}{CALLBACK}"
LINK_TABLES = ("background_job", "calendar_link_transaction", "calendar_link")
# The decided token key of the synthetic settings, and a second value no link was sealed with.
TOKEN_KEY = base64.urlsafe_b64encode(b"\x05" * 32).decode("ascii").rstrip("=")
OTHER_KEY = base64.urlsafe_b64encode(b"\x06" * 32).decode("ascii").rstrip("=")
NOT_LINKED = {"status": "not_linked"}
LINKED = {"status": "linked"}
ACCESS_LOST = {"status": "access_lost"}
NOT_PERMITTED = (403, {"detail": "not permitted"})
LINK_REFUSED = (409, {"detail": "link refused"})
TRY_LATER = (409, {"detail": "try again later"})


def calendar_env(**overrides: str) -> dict[str, str]:
    return {
        "APP_CALENDAR_PROVIDER": "google",
        "APP_GOOGLE_OAUTH_CLIENT_ID": gd.CLIENT_ID,
        "APP_GOOGLE_OAUTH_CLIENT_SECRET": gd.CLIENT_SECRET,
        "APP_GOOGLE_TOKEN_ENCRYPTION_KEY": TOKEN_KEY,
        **overrides,
    }


@pytest.fixture
def clean_links(pg: Postgres) -> None:
    with pg.connect() as connection:
        for table in LINK_TABLES:
            # Before revision 0015 exists the tables do not, and the test fails on its own terms.
            if connection.execute("SELECT to_regclass(%s)", (table,)).fetchone() != (None,):
                connection.execute(sql.SQL("TRUNCATE {} CASCADE").format(sql.Identifier(table)))


@pytest.fixture
def double() -> Iterator[gd.Double]:
    with gd.DoubleServer() as running:
        running.redirect_uri = REDIRECT_URI
        yield running


def adapter_exists() -> bool:
    try:
        return importlib.util.find_spec("app.integrations.google") is not None
    except ModuleNotFoundError:
        return False


def point_at(app: FastAPI, double: gd.Double) -> None:
    """The application's own provider, its endpoint addresses moved to the double."""
    if not adapter_exists():
        return
    from app.integrations.google import Endpoints

    provider = getattr(app.state, "calendar_provider", None)
    if provider is not None:
        # The Calendar API too: since EKO-5-03 the worker's poll lists the calendar (Q-7 A).
        provider.endpoints = Endpoints(
            authorization=double.authorization_endpoint,
            exchange_endpoint=double.token_endpoint,
            revocation=double.revocation_endpoint,
            calendar=double.calendar_endpoint,
        )


@dataclass
class Links:
    """The application under test, the double, and the worker's job step on the test's clock."""

    crm: Crm
    double: gd.Double
    clock: FakeClock

    @property
    def app(self) -> FastAPI:
        return self.crm.app

    @property
    def pg(self) -> Postgres:
        return self.crm.pg

    def login(self, subject: str, roles: list[Any]) -> Browser:
        return self.crm.login(subject, roles)

    def worker_jobs(self, key: str = TOKEN_KEY, provider: Any = None) -> "WorkerCalendar":
        """The worker's calendar jobs as the worker holds them across passes: its in-memory state
        survives between `run_once` calls, which `worker_step` (a new instance per pass) never
        shows. Since EKO-5-03 the link check is the worker's calendar poll (Q-7 A), so the runner
        holds the link jobs and the poll, as `app/worker.py` composes them."""
        from app.core.crypto import Sealer
        from app.data.calendar_links import CalendarLinkStore
        from app.services.calendar_link_jobs import LinkJobs

        chosen = provider if provider is not None else self.app.state.calendar_provider
        sealer = Sealer(base64.urlsafe_b64decode(key + "=" * (-len(key) % 4)))
        database = self.app.state.database
        jobs = LinkJobs(CalendarLinkStore(database), chosen, sealer)
        if importlib.util.find_spec("app.services.calendar_poll") is None:
            return WorkerCalendar(jobs, None)
        from app.data.calendar_events import CalendarEventStore
        from app.services.calendar_poll import CalendarPolls

        environment = self.app.state.calendar_queue.environment
        polls = CalendarPolls(
            CalendarLinkStore(database),
            CalendarEventStore(database, environment),
            chosen,
            sealer,
            environment,
        )
        return WorkerCalendar(jobs, polls)

    def worker_step(self, key: str = TOKEN_KEY, provider: Any = None) -> float | None:
        """One pass of the worker's calendar jobs at the test's instant; None before it exists."""
        if importlib.util.find_spec("app.services.calendar_link_jobs") is None:
            return None
        return self.worker_jobs(key, provider).run_once(self.clock.now())


@dataclass
class WorkerCalendar:
    """The link jobs and the calendar poll of one worker, one pass of each at an instant."""

    jobs: Any
    polls: Any

    def run_once(self, now: Any) -> float:
        wait: float = self.jobs.run_once(now)
        if self.polls is not None:
            wait = min(wait, self.polls.run_once(now))
        return wait


@pytest.fixture
def links(
    make_app: AppFactory,
    browser_for: Callable[[FastAPI], Browser],
    stub: oidc_stub.Stub,
    pg: Postgres,
    clock: FakeClock,
    clean_customers: None,
    clean_links: None,
    double: gd.Double,
) -> Links:
    app = make_app(**calendar_env())
    app.state.clock = clock
    point_at(app, double)
    return Links(Crm(app, pg, stub, browser_for), double, clock)


# The four operations ----------------------------------------------------------------------------


def start(browser: Browser, **kwargs: Any) -> httpx.Response:
    """A start names nothing: its body is an empty object."""
    return browser.send("POST", START, **{"json": {}, **kwargs})


def complete(browser: Browser, code: Any, state: Any, **kwargs: Any) -> httpx.Response:
    return browser.send("POST", COMPLETE, json={"code": code, "state": state}, **kwargs)


def status(browser: Browser, **kwargs: Any) -> httpx.Response:
    return browser.send("GET", LINK, **kwargs)


def unlink(browser: Browser, **kwargs: Any) -> httpx.Response:
    return browser.send("DELETE", LINK, **kwargs)


def status_of(browser: Browser) -> Any:
    response = status(browser)
    assert response.status_code == 200, response.text[:300]
    return response.json()


@dataclass(frozen=True)
class Started:
    url: str
    query: dict[str, str]

    @property
    def state(self) -> str:
        return self.query["state"]

    @property
    def challenge(self) -> str:
        return self.query["code_challenge"]


def started(response: httpx.Response) -> Started:
    assert response.status_code == 200, response.text[:300]
    url = response.json()["consent_url"]
    query = dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(url).query))
    return Started(url, query)


def link(
    links: Links, browser: Browser, *, scope: str | None = gd.SCOPE, **issue: Any
) -> httpx.Response:
    """A whole link: start, the consent at the double, the completion."""
    begun = started(start(browser))
    code = links.double.issue(begun.challenge, scope=scope, **issue)
    return complete(browser, code, begun.state)


def linked(links: Links, browser: Browser, **issue: Any) -> None:
    response = link(links, browser, **issue)
    assert (response.status_code, response.json()) == (200, LINKED), response.text[:300]


# Stored rows ------------------------------------------------------------------------------------


def rows_of(pg: Postgres, table: str) -> list[str]:
    if pg.rows("SELECT to_regclass(%s)", (table,)) == [(None,)]:
        return []
    query = sql.SQL("SELECT to_jsonb(t)::text FROM {} t ORDER BY 1").format(sql.Identifier(table))
    with pg.connect() as connection:
        return [row[0] for row in connection.execute(query).fetchall()]


def link_rows(pg: Postgres) -> list[str]:
    return rows_of(pg, "calendar_link")


def transaction_rows(pg: Postgres) -> list[str]:
    return rows_of(pg, "calendar_link_transaction")


def job_rows(pg: Postgres) -> list[str]:
    return rows_of(pg, "background_job")


def link_of(pg: Postgres, subject: str) -> dict[str, Any] | None:
    if pg.rows("SELECT to_regclass('calendar_link')") == [(None,)]:
        return None
    found = pg.rows(
        "SELECT state, token, granted_scope, linked_at, last_used_at, lost_at, id::text "
        "FROM calendar_link WHERE owner_subject = %s",
        (subject,),
    )
    if not found:
        return None
    [row] = found
    keys = ("state", "token", "granted_scope", "linked_at", "last_used_at", "lost_at", "id")
    return dict(zip(keys, row, strict=True))


def application_tables(pg: Postgres) -> list[str]:
    return [
        name
        for (name,) in pg.rows(
            "SELECT tablename FROM pg_tables WHERE schemaname = 'public' ORDER BY tablename"
        )
    ]


def snapshot(pg: Postgres, *, without: tuple[str, ...] = ()) -> dict[str, list[str]]:
    """Every row of every application table as text, but the tables named."""
    return {t: rows_of(pg, t) for t in application_tables(pg) if t not in without}


def database_dump(pg: Postgres) -> str:
    """The whole application database as `pg_dump` writes it, data only, as text."""
    result = subprocess.run(
        [
            "docker", "exec", pg.container, "pg_dump", "-U", "postgres", "-d", "eko",
            "--data-only", "--no-owner",
        ],
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=True,
    )  # fmt: skip
    return result.stdout


def stored_token(pg: Postgres, subject: str) -> bytes | None:
    found = link_of(pg, subject)
    if found is None or found["token"] is None:
        return None
    return bytes(found["token"])


def opened(sealed: bytes, subject: str, key: str = TOKEN_KEY) -> str:
    """The stored credential opened as the application opens it, under the key value given."""
    from app.core.crypto import Sealer
    from app.services.calendar_link import open_credential

    sealer = Sealer(base64.urlsafe_b64decode(key + "=" * (-len(key) % 4)))
    return open_credential(sealer, subject, sealed)
