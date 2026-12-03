"""EKO-4-06 carriers: EKO-4-04's (the shipped `create_app()` on real PostgreSQL 18 and the local
OIDC stub, a real session per synthetic staff member), bound here by name, with the services'
clock a fixed one the scene sets (ADR-0002-C13); the readers of every owned row; and the plants a
state no operation of this task can make: a visit with a chosen state, and a customer archived
before EKO-4-06 with its records still open (A-2 A). Every value is synthetic (ADR-0005).
"""

import json
import uuid
from datetime import datetime
from typing import Any

from psycopg import sql

from tests.runtime.eko201.conftest import Browser
from tests.runtime.eko401.conftest import plant_visit as plant_bare_visit
from tests.runtime.eko401.conftest import read_visit
from tests.runtime.eko404 import conftest as eko404
from tests.support.pg_instance import Postgres

pg = eko404.pg
clean = eko404.clean
stub = eko404.stub
clock = eko404.clock
make_app = eko404.make_app
browser_for = eko404.browser_for
clean_customers = eko404.clean_customers
crm = eko404.crm

# Every owned table (ADR-0003-C35), each row keyed by its identifier.
OWNED_TABLES = ("customer", "customer_contact", "visit", "note", "action", "action_status_change")
# The tables an archive must leave as they are or write only as its effects, with the column each
# row is keyed by: the owned tables, and since EKO-3-07 the calendar-transfer marks, which an
# archive never writes (the EKO-3-07 addendum, "#317 first").
WATCHED_TABLES = {**dict.fromkeys(OWNED_TABLES, "id"), "visit_calendar_transfer": "visit_id"}


def plant_visit(
    pg: Postgres,
    owner: str,
    customer_id: str,
    starts_at: datetime,
    ends_at: datetime,
    *,
    own_address: str | None = None,
    moved: bool = False,
    cancelled: bool = False,
) -> str:
    """A visit row written past the application with the stored flags given: the planning rules
    of EKO-4-01 are not what this task tests, and a visit in the past cannot be planned."""
    visit_id = plant_bare_visit(pg, owner, customer_id, starts_at, ends_at, own_address)
    pg.rows(
        "UPDATE visit SET moved = %s, cancelled = %s WHERE id = %s RETURNING id",
        (moved, cancelled, visit_id),
    )
    return visit_id


def plant_archived(pg: Postgres, customer_id: str, at: datetime) -> None:
    """The customer archived past the application, its visits and actions left as they are: the
    state of a customer archived before EKO-4-06 (A-2 A), the technique of `test_eko407_k01`."""
    pg.rows("UPDATE customer SET archived_at = %s WHERE id = %s RETURNING id", (at, customer_id))


def archived_at(pg: Postgres, customer_id: str) -> datetime | None:
    [(at,)] = pg.rows("SELECT archived_at FROM customer WHERE id = %s", (customer_id,))
    found: datetime | None = at
    return found


def raw_visit(pg: Postgres, visit_id: str) -> str:
    """Every column of the visit row as text: what "byte-equal" compares."""
    [(row,)] = pg.rows("SELECT to_jsonb(v)::text FROM visit v WHERE id = %s", (visit_id,))
    return str(row)


def visit_but_cancelled(pg: Postgres, visit_id: str) -> str:
    """Every column of the visit row but the Cancelled fact, as text."""
    [(row,)] = pg.rows(
        "SELECT (to_jsonb(v) - 'cancelled')::text FROM visit v WHERE id = %s", (visit_id,)
    )
    return str(row)


def stored_flags(pg: Postgres, visit_id: str) -> tuple[bool, bool]:
    """(moved, cancelled) as stored."""
    [(moved, cancelled)] = pg.rows("SELECT moved, cancelled FROM visit WHERE id = %s", (visit_id,))
    return bool(moved), bool(cancelled)


def visit_state(browser: Browser, visit_id: str) -> str:
    response = read_visit(browser, visit_id)
    assert response.status_code == 200, response.text[:300]
    state: str = response.json()["state"]
    return state


def action_but_status(pg: Postgres, action_id: str) -> str:
    """Every column of the action row but its status, as text."""
    [(row,)] = pg.rows(
        "SELECT (to_jsonb(a) - 'status')::text FROM action a WHERE id = %s", (action_id,)
    )
    return str(row)


def change_rows_of(pg: Postgres, action_id: str) -> list[dict[str, Any]]:
    """The stored status-change rows of one action, in recording order."""
    return [
        json.loads(row)
        for (row,) in pg.rows(
            "SELECT to_jsonb(c)::text FROM action_status_change c WHERE action_id = %s "
            "ORDER BY position",
            (action_id,),
        )
    ]


def owned_rows(pg: Postgres) -> dict[str, dict[str, str]]:
    """Every row of every watched table, each as its text, keyed by table and identifier."""
    found: dict[str, dict[str, str]] = {}
    with pg.connect() as connection:
        for table, key in WATCHED_TABLES.items():
            query = sql.SQL("SELECT {}::text, to_jsonb(t)::text FROM {} t").format(
                sql.Identifier(key), sql.Identifier(table)
            )
            found[table] = dict(connection.execute(query).fetchall())
    return found


def changed_rows(
    before: dict[str, dict[str, str]], after: dict[str, dict[str, str]]
) -> dict[str, set[str]]:
    """Per watched table, the identifiers of the rows added, removed or changed."""
    return {
        table: {
            row_id
            for row_id in before[table].keys() | after[table].keys()
            if before[table].get(row_id) != after[table].get(row_id)
        }
        for table in WATCHED_TABLES
    }


def nowhere() -> str:
    """A well-formed identifier that exists nowhere."""
    return str(uuid.uuid4())
