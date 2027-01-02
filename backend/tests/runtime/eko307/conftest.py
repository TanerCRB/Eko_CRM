"""EKO-3-07 carriers: EKO-4-04's (the shipped `create_app()` on real PostgreSQL 18 and the local
OIDC stub, a real session per synthetic staff member, the application's clock the test's), bound
here by name, the reassignment call, and the readers of every owned table, the staff display-name
copy and the transfer storage.

The customers, visits, notes and actions a scenario needs are planted through SQL as their
revisions hold them: visits ending exactly at the injected instant, cancelled or Moved ones, a
visit another rep owns on a customer, a manager-created action, none of which an operation of an
earlier task can make at a chosen instant. Every value is synthetic (ADR-0005).
"""

import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any

import httpx
from psycopg import sql

from tests.runtime.eko201.conftest import Browser
from tests.runtime.eko301.conftest import MANAGER
from tests.runtime.eko403.conftest import plant_note
from tests.runtime.eko404 import conftest as eko404
from tests.runtime.eko404.conftest import CANCELLED, DONE, IN_PROGRESS, TO_DO, plant_action
from tests.support.frontend_contract import REASSIGN_TARGET_REFUSED_DETAIL
from tests.support.pg_instance import Postgres

pg = eko404.pg
clean = eko404.clean
stub = eko404.stub
clock = eko404.clock
make_app = eko404.make_app
browser_for = eko404.browser_for
clean_customers = eko404.clean_customers
crm = eko404.crm

REASSIGN = "/api/customers/reassign"
# The instant of EKO-2-01's test clock, which every scenario here starts from; not the wall clock.
NOW = datetime(2026, 11, 12, 8, 0, tzinfo=UTC)
CORRELATION = "eko-correlation-id"
REP_C = "5a1e0307-0000-4000-8000-00000000000c"
REP_D = "5a1e0307-0000-4000-8000-00000000000d"
NOT_PERMITTED = (403, {"detail": "not permitted"})
NOT_FOUND = (404, {"detail": "not found"})
TARGET_REFUSED = (409, {"detail": REASSIGN_TARGET_REFUSED_DETAIL})
# Well-formed identifiers that exist nowhere.
NOWHERE = "5a1e0307-0000-4000-8000-00000000dead"
NOWHERE_TOO = "5a1e0307-0000-4000-8000-00000000beef"
# Every owned table, the copy and the transfer storage: what "nothing changes" compares.
SNAPSHOT_TABLES = (
    "customer",
    "customer_contact",
    "visit",
    "note",
    "action",
    "action_status_change",
    "staff_display_name",
    "visit_calendar_transfer",
    "calendar_event",
    "background_job",
)
# The visits planted on a customer, by what they are at the injected instant (G-1 A). `future`
# ones move with their customer; the others stay. `by_c` is owned by rep C, whoever owns the
# customer.
FUTURE_VISITS = ("later", "under_way", "ends_after", "moved", "by_c")
PAST_VISITS = ("ends_at_now", "held", "cancelled_later")
OPEN_ACTIONS = ("to_do", "in_progress", "manager_to_do")
CLOSED_ACTIONS = ("done", "cancelled")


def reassign(
    browser: Browser, customer_ids: list[str], target: str, **extra: Any
) -> httpx.Response:
    return browser.send(
        "POST", REASSIGN, json={"customer_ids": customer_ids, "target": target, **extra}
    )


def reassign_raw(browser: Browser, payload: Any) -> httpx.Response:
    return browser.send("POST", REASSIGN, json=payload)


def answer(response: httpx.Response) -> tuple[int, bytes, list[tuple[str, str]]]:
    """Status, body and headers but `Eko-Correlation-Id`: "byte-equal" (ADR-0003-C33)."""
    headers = sorted((k.lower(), v) for k, v in response.headers.multi_items())
    return response.status_code, response.content, [h for h in headers if h[0] != CORRELATION]


def status_and_json(response: httpx.Response) -> tuple[int, Any]:
    return response.status_code, response.json()


def moved(response: httpx.Response) -> None:
    assert response.status_code == 204, response.text[:500]
    assert response.content == b""


def snapshot(pg: Postgres) -> dict[str, list[str]]:
    """Every row of every table of `SNAPSHOT_TABLES`, every column as text; a table the schema
    does not hold yet is empty."""
    rows: dict[str, list[str]] = {}
    with pg.connect() as connection:
        for table in SNAPSHOT_TABLES:
            if connection.execute("SELECT to_regclass(%s)", (table,)).fetchone() == (None,):
                rows[table] = []
                continue
            query = sql.SQL("SELECT to_jsonb(t)::text FROM {} t ORDER BY 1").format(
                sql.Identifier(table)
            )
            rows[table] = [row[0] for row in connection.execute(query).fetchall()]
    return rows


def _by_id(pg: Postgres, query: sql.Composed) -> dict[str, str]:
    with pg.connect() as connection:
        return {identifier: value for identifier, value in connection.execute(query).fetchall()}


def owners(pg: Postgres, table: str) -> dict[str, str]:
    query = sql.SQL("SELECT id::text, owner_subject FROM {}").format(sql.Identifier(table))
    return _by_id(pg, query)


def without_owner(pg: Postgres, table: str) -> dict[str, str]:
    """Every row of an owner-carrying table with its `owner_subject` left out, as text."""
    query = sql.SQL("SELECT id::text, (to_jsonb(t) - 'owner_subject')::text FROM {} t").format(
        sql.Identifier(table)
    )
    return _by_id(pg, query)


def marks(pg: Postgres) -> dict[str, tuple[str, datetime]]:
    """The transfer storage, by visit: the previous owner and the instant."""
    return {
        visit_id: (previous, at)
        for visit_id, previous, at in pg.rows(
            "SELECT visit_id::text, from_owner_subject, reassigned_at FROM visit_calendar_transfer"
        )
    }


def queued(pg: Postgres) -> dict[str, tuple[str, datetime]]:
    """What a reassignment queued for the calendars (EKO-5-06), by visit: the owner a create waits
    for and the instant it was queued."""
    rows = pg.rows(
        "SELECT e.visit_id::text, e.owner_subject, j.created_at FROM background_job j "
        "JOIN calendar_event e ON e.id = j.record_id WHERE j.kind = 'create_event'"
    )
    found = {visit_id: (owner, at) for visit_id, owner, at in rows}
    assert len(found) == len(rows), "a visit has two creates waiting"
    return found


def removals(pg: Postgres) -> dict[str, str]:
    """The deletions queued, by visit: the owner whose calendar holds the event."""
    return {
        visit_id: owner
        for visit_id, owner in pg.rows(
            "SELECT e.visit_id::text, e.owner_subject FROM background_job j "
            "JOIN calendar_event e ON e.id = j.record_id WHERE j.kind = 'delete_event'"
        )
    }


def plant_record(pg: Postgres, visit_id: str, owner: str) -> str:
    """The record of an event the provider confirmed in `owner`'s calendar."""
    record_id = str(uuid.uuid4())
    pg.rows(
        "INSERT INTO calendar_event (id, visit_id, owner_subject, event_id, state, "
        "create_sent_at, confirmed_at, created_at) "
        "VALUES (%s, %s, %s, %s, 'confirmed', %s, %s, %s) RETURNING id",
        (record_id, visit_id, owner, uuid.uuid4().hex, NOW, NOW, NOW),
    )
    return record_id


def plant_customer(
    pg: Postgres,
    owner: str,
    name: str,
    *,
    street: str | None = "ul. Polna 7",
    town: str | None = "Żnin",
    archived_at: datetime | None = None,
    contact: str | None = None,
) -> str:
    """A customer stored as revision 0009 holds one, with one phone contact when `contact`."""
    customer_id = str(uuid.uuid4())
    pg.rows(
        "INSERT INTO customer (id, name, country, owner_subject, street, town, archived_at) "
        "VALUES (%s, %s, 'PL', %s, %s, %s, %s) RETURNING id",
        (customer_id, name, owner, street, town, archived_at),
    )
    if contact is not None:
        pg.rows(
            "INSERT INTO customer_contact (id, customer_id, position, kind, value, note, "
            "is_primary) VALUES (%s, %s, 0, 'phone', %s, 'biuro', true) RETURNING id",
            (str(uuid.uuid4()), customer_id, contact),
        )
    return customer_id


def plant_visit(
    pg: Postgres,
    owner: str,
    customer_id: str,
    starts_at: datetime,
    ends_at: datetime,
    *,
    cancelled: bool = False,
    moved: bool = False,
    own_address: str | None = None,
) -> str:
    """A visit row written past the application, as revision 0011 holds one."""
    visit_id = str(uuid.uuid4())
    pg.rows(
        "INSERT INTO visit (id, customer_id, owner_subject, starts_at, ends_at, own_address, "
        "moved, cancelled) VALUES (%s, %s, %s, %s, %s, %s, %s, %s) RETURNING id",
        (visit_id, customer_id, owner, starts_at, ends_at, own_address, moved, cancelled),
    )
    return visit_id


def visit_times(now: datetime) -> dict[str, tuple[datetime, datetime, bool, bool]]:
    """Start, end, cancelled and Moved of each planted visit kind, around the injected instant."""
    hour, day, tick = timedelta(hours=1), timedelta(days=1), timedelta(microseconds=1)
    return {
        "later": (now + day, now + day + hour, False, False),
        "under_way": (now - hour / 2, now + hour / 2, False, False),
        "ends_after": (now - hour, now + tick, False, False),
        "moved": (now + 3 * day, now + 3 * day + hour, False, True),
        "by_c": (now + 4 * day, now + 4 * day + hour, False, False),
        "ends_at_now": (now - hour, now, False, False),
        "held": (now - day, now - day + hour, False, False),
        "cancelled_later": (now + 2 * day, now + 2 * day + hour, True, False),
    }


@dataclass(frozen=True)
class Holdings:
    """One planted customer and what it holds, by kind."""

    customer: str
    visits: dict[str, str]
    notes: dict[str, str]
    actions: dict[str, str]

    @property
    def future(self) -> set[str]:
        return {self.visits[kind] for kind in FUTURE_VISITS}

    @property
    def past(self) -> set[str]:
        return {self.visits[kind] for kind in PAST_VISITS}

    @property
    def open(self) -> set[str]:
        return {self.actions[kind] for kind in OPEN_ACTIONS}

    @property
    def closed(self) -> set[str]:
        return {self.actions[kind] for kind in CLOSED_ACTIONS}


def plant_holdings(
    pg: Postgres,
    owner: str,
    name: str,
    now: datetime,
    *,
    town: str | None = "Żnin",
    archived_at: datetime | None = None,
) -> Holdings:
    """A customer of `owner` with a contact, the visits of `visit_times` (the `by_c` one owned by
    rep C), a note on the customer and one on the Held visit by `owner`, and actions from the
    customer note in every status plus a To do one the manager created for `owner`."""
    customer_id = plant_customer(
        pg, owner, name, town=town, archived_at=archived_at, contact="+48601307000"
    )
    visits = {
        kind: plant_visit(
            pg,
            REP_C if kind == "by_c" else owner,
            customer_id,
            starts,
            ends,
            cancelled=cancelled,
            moved=moved_flag,
        )
        for kind, (starts, ends, cancelled, moved_flag) in visit_times(now).items()
    }
    notes = {
        "on_customer": plant_note(pg, owner, customer_id, f"Notatka {name}"),
        "on_held": plant_note(pg, owner, customer_id, f"Wizyta {name}", visits["held"]),
    }
    source = notes["on_customer"]
    actions = {
        "to_do": plant_action(pg, source, owner, owner, status=TO_DO),
        "in_progress": plant_action(pg, source, owner, owner, status=IN_PROGRESS),
        "done": plant_action(pg, source, owner, owner, status=DONE),
        "cancelled": plant_action(pg, source, owner, owner, status=CANCELLED),
        "manager_to_do": plant_action(pg, source, owner, MANAGER, status=TO_DO, by_manager=True),
    }
    return Holdings(customer_id, visits, notes, actions)
