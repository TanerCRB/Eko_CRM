"""EKO-3-07 K-02, the migration (ADR-0004 *Expand -> deploy -> contract*; the Story's "customers,
visits, notes and actions stored by earlier tasks are not rewritten by any migration this task
needs"): revision 0014 only adds the transfer storage. Every customer, contact, visit, note, action
and status-change row stored at 0013 is byte-equal after `migrate` upgrades the database, and the
reads of them answer byte-equal.

The database is one of its own on the test's server, brought to 0013 by this backend's tree with
revision 0014 and every later one left out. The application is the shipped `create_app()` on that
database, before and after the upgrade. Runtime, on real PostgreSQL and the OIDC stub; every value
is synthetic.
"""

import shutil
import uuid
from collections.abc import Callable, Iterator
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import httpx
import pytest
from fastapi import FastAPI

from tests.runtime.eko201.conftest import AppFactory, Browser, FakeClock
from tests.runtime.eko301.conftest import REP_A, Crm
from tests.runtime.eko303.conftest import connect_to, new_database, rows_of, run_migrate, versions
from tests.runtime.eko401.conftest import CORRELATION
from tests.runtime.upgrade_reference import head_twin
from tests.support import oidc_stub
from tests.support.pg_instance import BACKEND, Postgres

pytestmark = pytest.mark.runtime

TWIN = "eko307_k02_side_twin"
SIDE = "eko307_k02_side"
NOW = datetime(2026, 12, 3, 12, 0, tzinfo=UTC)
ROWS = {
    "customer": "SELECT id::text, to_jsonb(t)::text FROM customer t ORDER BY id",
    "customer_contact": "SELECT id::text, to_jsonb(t)::text FROM customer_contact t ORDER BY id",
    # Revision 0017 (EKO-5-03) adds `awaiting_decision`, `false` on every row it finds.
    "visit": "SELECT id::text, (to_jsonb(t) - 'awaiting_decision')::text FROM visit t ORDER BY id",
    "note": "SELECT id::text, to_jsonb(t)::text FROM note t ORDER BY id",
    "action": "SELECT id::text, to_jsonb(t)::text FROM action t ORDER BY id",
    "action_status_change": (
        "SELECT id::text, to_jsonb(t)::text FROM action_status_change t ORDER BY id"
    ),
}


def tree_as_of_0013(directory: Path) -> Path:
    """This backend with revision 0014 and every later one left out, so its `migrate` brings a
    database to 0013 exactly as the code before this task did."""
    target = directory / "backend-0013"
    skipped = shutil.ignore_patterns("__pycache__", "001[4-9]_*", "00[2-9][0-9]_*")
    shutil.copytree(BACKEND / "app", target / "app", ignore=skipped)
    shutil.copytree(BACKEND / "migrations", target / "migrations", ignore=skipped)
    shutil.copy2(BACKEND / "alembic.ini", target / "alembic.ini")
    return target


def plant(pg: Postgres) -> dict[str, str]:
    """At 0013: a customer with a contact, a future and a past visit, a note on each, and an
    action in progress with its status change."""
    names = ("customer", "contact", "future", "past", "note_future", "note_past", "action")
    ids = {name: str(uuid.uuid4()) for name in names}
    with connect_to(pg, SIDE) as connection:
        connection.execute(
            "INSERT INTO customer (id, name, country, owner_subject, street, town) "
            "VALUES (%s, 'Gospodarstwo K02 307', 'PL', %s, 'ul. Polna 2', 'Żnin')",
            (ids["customer"], REP_A),
        )
        connection.execute(
            "INSERT INTO customer_contact (id, customer_id, position, kind, value, note, "
            "is_primary) VALUES (%s, %s, 0, 'phone', '+48601307020', 'biuro', true)",
            (ids["contact"], ids["customer"]),
        )
        for name, day in (("future", 4), ("past", 1)):
            connection.execute(
                "INSERT INTO visit (id, customer_id, owner_subject, starts_at, ends_at, "
                "own_address, moved, cancelled) VALUES (%s, %s, %s, %s, %s, NULL, false, false)",
                (
                    ids[name],
                    ids["customer"],
                    REP_A,
                    datetime(2026, 12, day, 9, 0, tzinfo=UTC),
                    datetime(2026, 12, day, 10, 0, tzinfo=UTC),
                ),
            )
            connection.execute(
                "INSERT INTO note (id, customer_id, visit_id, author_subject, text, by_manager, "
                "created_at) VALUES (%s, %s, %s, %s, %s, false, '2026-12-01T09:00:00Z')",
                (ids[f"note_{name}"], ids["customer"], ids[name], REP_A, f"Notatka {name}"),
            )
        connection.execute(
            "INSERT INTO action (id, note_id, customer_id, owner_subject, author_subject, "
            "description, due_date, status, by_manager, created_at) VALUES "
            "(%s, %s, %s, %s, %s, 'Akcja K02', NULL, 'in_progress', false, "
            "'2026-12-01T10:00:00Z')",
            (ids["action"], ids["note_past"], ids["customer"], REP_A, REP_A),
        )
        connection.execute(
            "INSERT INTO action_status_change (id, action_id, position, from_status, to_status, "
            "changer_subject, by_manager, changed_at) VALUES "
            "(%s, %s, 1, 'to_do', 'in_progress', %s, false, '2026-12-01T11:00:00Z')",
            (str(uuid.uuid4()), ids["action"], REP_A),
        )
    return ids


def comparable(response: httpx.Response) -> tuple[int, bytes, list[tuple[str, str]]]:
    headers = sorted((k.lower(), v) for k, v in response.headers.multi_items())
    return response.status_code, response.content, [h for h in headers if h[0] != CORRELATION]


def reads(rep_a: Browser, ids: dict[str, str]) -> dict[str, httpx.Response]:
    return {
        "customer": rep_a.send("GET", f"/api/customers/{ids['customer']}"),
        "visits": rep_a.send("GET", "/api/visits"),
        "future": rep_a.send("GET", f"/api/visits/{ids['future']}"),
        "past": rep_a.send("GET", f"/api/visits/{ids['past']}"),
        "visit_notes": rep_a.send("GET", f"/api/visits/{ids['past']}/notes"),
        "customer_notes": rep_a.send("GET", f"/api/customers/{ids['customer']}/notes"),
        "action": rep_a.send("GET", f"/api/actions/{ids['action']}"),
    }


class Upgraded:
    def __init__(
        self, pg: Postgres, ids: dict[str, str], rows: dict[str, Any], answers: dict[str, Any]
    ) -> None:
        self.pg, self.ids, self.rows, self.answers = pg, ids, rows, answers


@pytest.fixture
def upgraded(
    pg: Postgres,
    stub: oidc_stub.Stub,
    make_app: AppFactory,
    browser_for: Callable[[FastAPI], Browser],
    tmp_path: Path,
) -> Iterator[tuple[Upgraded, Browser]]:
    new_database(pg, SIDE)
    code, output = run_migrate(pg, SIDE, tree_as_of_0013(tmp_path))
    assert code == 0, output[-2000:]
    assert versions(pg, SIDE) == ["0013"]
    ids = plant(pg)
    # The pre-upgrade snapshot, by SQL (D-5 on #329): head code is not run on the old revision.
    rows = {table: rows_of(pg, SIDE, query) for table, query in ROWS.items()}
    assert rows_of(pg, SIDE, "SELECT to_regclass('visit_calendar_transfer')::text") == [(None,)]
    code, output = run_migrate(pg, SIDE)
    assert code == 0, output[-2000:]
    assert versions(pg, SIDE) == ["0018"]
    # The reference: the same rows, restored into a database of their own at head.
    head_twin(pg, TWIN, rows)
    twin: FastAPI = make_app(APP_DB_NAME=TWIN)
    twin.state.clock = FakeClock(NOW)
    reference = Crm(twin, pg, stub, browser_for).login(REP_A, ["rep"])
    answers = {name: comparable(r) for name, r in reads(reference, ids).items()}
    assert all(a[0] == 200 for a in answers.values()), {k: a[0] for k, a in answers.items()}
    app: FastAPI = make_app(APP_DB_NAME=SIDE)
    app.state.clock = FakeClock(NOW)
    rep_a = Crm(app, pg, stub, browser_for).login(REP_A, ["rep"])
    yield Upgraded(pg, ids, rows, answers), rep_a


def test_k02_the_upgrade_rewrites_no_stored_row(upgraded: tuple[Upgraded, Browser]) -> None:
    state, _ = upgraded
    assert all(state.rows.values()), "nothing planted: the comparison would be vacuous"
    for table, query in ROWS.items():
        assert rows_of(state.pg, SIDE, query) == state.rows[table], table


def test_k02_stored_records_read_byte_equal_after_the_upgrade(
    upgraded: tuple[Upgraded, Browser],
) -> None:
    state, rep_a = upgraded
    assert {name: comparable(r) for name, r in reads(rep_a, state.ids).items()} == state.answers


def test_k02_the_upgrade_adds_only_the_empty_transfer_storage(
    upgraded: tuple[Upgraded, Browser],
) -> None:
    state, _ = upgraded
    assert rows_of(state.pg, SIDE, "SELECT count(*) FROM visit_calendar_transfer") == [(0,)]
    tables = rows_of(
        state.pg,
        SIDE,
        "SELECT table_name::text FROM information_schema.tables WHERE table_schema = 'public' "
        "AND table_name LIKE 'visit%%' ORDER BY 1",
    )
    # The upgrade runs to head: revision 0016 (EKO-5-02) adds the visit's flag table too.
    assert tables == [("visit",), ("visit_calendar_sync",), ("visit_calendar_transfer",)]
    assert rows_of(state.pg, SIDE, "SELECT count(*) FROM visit_calendar_sync") == [(0,)]
