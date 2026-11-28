"""EKO-3-09 carriers: EKO-3-05's (the shipped `create_app()` on real PostgreSQL 18, the local OIDC
stub, a real session per synthetic staff member, the application's clock the test's), bound here
by name, and what the likely-duplicate warning criteria compare: the warning field, an answer
with the identifiers of the caller's own customers replaced by role names (K-03), and a way to
rebuild a scenario from no customers, so two worlds differ in one stored value only; and the
fault that makes the warning lookup alone fail (K-05 (d), K-06).

Every value is synthetic (ADR-0005); NIPs are built at run time (EKO-3-02 G-7 A).
"""

import re
import threading
from collections.abc import Iterator
from typing import Any

import httpx
import psycopg
import pytest
from psycopg import sql
from sqlalchemy import Engine, event
from sqlalchemy.exc import OperationalError

from tests.runtime.eko201.conftest import Browser
from tests.runtime.eko301.conftest import CUSTOMERS, OWNED_TABLES, Crm
from tests.runtime.eko305 import conftest as eko305
from tests.runtime.eko305.conftest import CORRELATION, edit
from tests.support.pg_instance import Postgres

pg = eko305.pg
clean = eko305.clean
stub = eko305.stub
clock = eko305.clock
make_app = eko305.make_app
browser_for = eko305.browser_for
clean_customers = eko305.clean_customers
seed = eko305.seed
crm = eko305.crm

# The gate-1 contract (A-5 A, A-6 A): one optional top-level field, absent when nothing matches.
FIELD = "likely_duplicates"
PHONE, EMAIL, NAME_AND_TOWN = "phone", "email", "name_and_town"
# Every key of a customer answer before EKO-3-09, in the order it is serialised.
CUSTOMER_KEYS = [
    "id",
    "name",
    "country",
    "street",
    "postal_code",
    "town",
    "voivodeship",
    "county",
    "tax_id",
    "contacts",
    "archived",
]
UUID_FORM = re.compile(rb"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}")


def phone(value: str, note: str | None = None, primary: bool = False) -> dict[str, Any]:
    return {"kind": "phone", "value": value, "note": note, "primary": primary}


def email(value: str, note: str | None = None, primary: bool = False) -> dict[str, Any]:
    return {"kind": "email", "value": value, "note": note, "primary": primary}


def body(
    name: str, town: str | None = None, *contacts: dict[str, Any], **fields: Any
) -> dict[str, Any]:
    found: dict[str, Any] = {"name": name, **fields, "contacts": list(contacts)}
    if town is not None:
        found["town"] = town
    return found


def create(browser: Browser, request: Any) -> httpx.Response:
    return browser.send("POST", CUSTOMERS, json=request)


def created(browser: Browser, request: Any) -> str:
    response = create(browser, request)
    assert response.status_code == 201, response.text[:300]
    identifier: str = response.json()["id"]
    return identifier


def save(browser: Browser, operation: str, request: Any, target: str | None) -> httpx.Response:
    """A create, or an edit of `target`: the two operations K-01..K-05 run alike."""
    if operation == "create":
        return create(browser, request)
    assert target is not None
    return edit(browser, target, request)


SUCCESS = {"create": 201, "edit": 200}


def warning(response: httpx.Response) -> list[dict[str, Any]] | None:
    """The warning's entries as answered, or None when the field is absent."""
    found: dict[str, Any] = response.json()
    if FIELD not in found:
        return None
    entries: list[dict[str, Any]] = found[FIELD]
    return entries


def entries_by_id(response: httpx.Response) -> dict[str, list[str]]:
    """Each entry's identifier and its matched rules, sorted: the order of neither is part of
    the contract. An identifier or a rule listed twice fails."""
    entries = warning(response)
    assert entries, f"no warning: {response.text[:300]}"
    for entry in entries:
        assert set(entry) == {"customer_id", "matched"}, entry
        assert len(entry["matched"]) == len(set(entry["matched"])), entry
    ids = [entry["customer_id"] for entry in entries]
    assert len(ids) == len(set(ids)), f"a customer listed more than once: {ids}"
    return {entry["customer_id"]: sorted(entry["matched"]) for entry in entries}


def ruled(*rules: str) -> list[str]:
    return sorted(rules)


def without_warning(response: httpx.Response) -> dict[str, Any]:
    found: dict[str, Any] = response.json()
    return {k: v for k, v in found.items() if k != FIELD}


def assert_unwarned(response: httpx.Response, status: int) -> None:
    """The answer of a save with no match: its status, exactly the keys a customer answer had
    before EKO-3-09, and no trace of the field."""
    assert response.status_code == status, response.text[:300]
    assert list(response.json()) == CUSTOMER_KEYS, response.text[:300]
    assert FIELD.encode() not in response.content


def headers(response: httpx.Response) -> list[tuple[str, str]]:
    found = sorted((k.lower(), v) for k, v in response.headers.multi_items())
    return [h for h in found if h[0] != CORRELATION]


def masked(response: httpx.Response, own: dict[str, str]) -> tuple[int, bytes, list[Any]]:
    """Status, body and headers but `Eko-Correlation-Id`, every identifier in the body replaced
    by the role name `own` gives it (K-03). An identifier not in `own` fails: only the caller's
    own customers may be named."""
    content = response.content
    for found in set(UUID_FORM.findall(content)):
        assert found.decode() in own, f"an identifier not of the caller's own: {found!r}"
    for identifier, role in own.items():
        content = content.replace(identifier.encode(), role.encode())
    return response.status_code, content, headers(response)


def owner_of(crm: Crm, customer_id: str) -> str | None:
    rows = crm.pg.rows("SELECT owner_subject FROM customer WHERE id = %s", (customer_id,))
    return None if not rows else str(rows[0][0])


def empty_customers(pg: Postgres) -> None:
    """No customer and no contact stored; the sessions stay, so the callers stay logged in."""
    with pg.connect() as connection:
        for table in OWNED_TABLES:
            connection.execute(sql.SQL("TRUNCATE {} CASCADE").format(sql.Identifier(table)))


def stored_once(crm: Crm, name: str) -> tuple[str, list[tuple[Any, ...]]]:
    """The one customer stored with `name`, and its contacts' kind, value and note in order."""
    rows = crm.pg.rows("SELECT id::text FROM customer WHERE name = %s", (name,))
    assert len(rows) == 1, f"{len(rows)} customers stored with that name"
    customer_id = str(rows[0][0])
    contacts = crm.pg.rows(
        "SELECT kind, value, note FROM customer_contact WHERE customer_id = %s ORDER BY position",
        (customer_id,),
    )
    return customer_id, contacts


def is_lookup(statement: str) -> bool:
    """The warning lookup's statement, told apart by the column it labels with the last rule:
    the edit's own "already held" statements and the list's search fold values too."""
    return statement.startswith("SELECT ") and " AS name_and_town" in statement


class Statements:
    """Every statement the application's engine sends, as text, while installed."""

    def __init__(self, engine: Engine) -> None:
        self.engine = engine
        self.seen: list[str] = []
        event.listen(engine, "before_cursor_execute", self._seen)

    def _seen(self, conn: Any, cursor: Any, statement: str, *rest: Any) -> None:
        self.seen.append(statement)

    def lookups(self) -> list[str]:
        return [s for s in self.seen if is_lookup(s)]

    def remove(self) -> None:
        event.remove(self.engine, "before_cursor_execute", self._seen)


@pytest.fixture
def statements(crm: Crm) -> Iterator[Statements]:
    recorder = Statements(crm.app.state.database.engine)
    yield recorder
    recorder.remove()


class LookupFault:
    """Makes the warning lookup fail once armed: refused by PostgreSQL (`database`) or by a driver
    error raised in process (`process`). Test instrumentation on the application's own engine."""

    def __init__(self, engine: Engine, pg: Postgres) -> None:
        self.engine = engine
        self.pg = pg
        self.mode: str | None = None
        self.fired = 0
        self.holder: psycopg.Connection[Any] | None = None
        self.lock = threading.Lock()
        event.listen(engine, "before_cursor_execute", self._sent)

    def _sent(self, conn: Any, cursor: Any, statement: str, *rest: Any) -> None:
        if self.mode is None or not is_lookup(statement):
            return
        mode, self.mode = self.mode, None
        self.fired += 1
        if mode == "process":
            raise OperationalError(statement, None, psycopg.OperationalError("synthetic fault"))
        with self.lock:
            self.holder = self.pg.connect(autocommit=False)
            # Bounded: a lookup inside the save's transaction would hold this lock off forever.
            self.holder.execute("SET lock_timeout = '5s'")
            self.holder.execute("LOCK TABLE customer IN ACCESS EXCLUSIVE MODE")
        cursor.execute("SET LOCAL lock_timeout = '200ms'")

    def release(self) -> None:
        with self.lock:
            if self.holder is not None:
                self.holder.rollback()
                self.holder.close()
                self.holder = None

    def remove(self) -> None:
        self.release()
        event.remove(self.engine, "before_cursor_execute", self._sent)


@pytest.fixture
def fault(crm: Crm) -> Iterator[LookupFault]:
    armed = LookupFault(crm.app.state.database.engine, crm.pg)
    yield armed
    armed.remove()
