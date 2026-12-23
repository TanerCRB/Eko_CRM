"""EKO-4-02 K-06, runtime half (ADR-0004 *Expand -> deploy -> contract* and its addendum of
2026-11-26 "An expand step adding a record state"; ADR-0002-C13; gate 1 A-8 A): the upgrade from
0010 rewrites no visit. Visits planted at revision 0010, future, in progress and past, read back
after the upgrade with every value they had, not Moved, not Cancelled, and with their state
derived from their end and the application's clock; an `INSERT` naming no new column, as
EKO-4-01's does, stores a visit that is neither Moved nor Cancelled.

The database is one of its own on the test's server, brought to 0010 by this backend's tree with
revision 0011 left out, then upgraded by `migrate` as it runs. The application is the shipped
`create_app()` on that database. The previous release on the upgraded schema is not judged here
(A-8 A: no release at 0010 is published, so that leg would prove nothing today). Runtime, on real
PostgreSQL and the OIDC stub; every value is synthetic.
"""

import shutil
import uuid
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest
from fastapi import FastAPI

from tests.runtime.eko201.conftest import AppFactory, Browser, FakeClock
from tests.runtime.eko301.conftest import REP_A, Crm
from tests.runtime.eko303.conftest import (
    connect_to,
    new_database,
    rows_of,
    run_migrate,
    versions,
)
from tests.runtime.eko402.conftest import cancel, ok
from tests.support import oidc_stub
from tests.support.pg_instance import BACKEND, Postgres

pytestmark = pytest.mark.runtime

SIDE = "eko402_k06_side"
NOW = datetime(2026, 11, 30, 12, 0, tzinfo=UTC)
# (start, end) around NOW: a future visit, one in progress and a past one.
PLANTED = {
    "future": (datetime(2026, 12, 1, 9, 0, tzinfo=UTC), datetime(2026, 12, 1, 10, 0, tzinfo=UTC)),
    "in-progress": (NOW.replace(hour=11, minute=30), NOW.replace(hour=12, minute=30)),
    "past": (datetime(2026, 11, 29, 9, 0, tzinfo=UTC), datetime(2026, 11, 29, 10, 0, tzinfo=UTC)),
}
EXPECTED_STATE = {"future": "planned", "in-progress": "planned", "past": "held"}
# EKO-4-01's own insert: it names no column revision 0011 adds.
INSERT = (
    "INSERT INTO visit (id, customer_id, owner_subject, starts_at, ends_at, own_address) "
    "VALUES (%s, %s, %s, %s, %s, %s)"
)
ROWS_AS_AT_0010 = (
    "SELECT id::text, (to_jsonb(v) - 'moved' - 'cancelled' - 'awaiting_decision')::text "
    "FROM visit v ORDER BY id"
)
NEW_COLUMNS = "SELECT id::text, moved, cancelled FROM visit ORDER BY id"


def tree_as_of_0010(directory: Path) -> Path:
    """This backend with revision 0011 and every later one left out, so its `migrate` brings a
    database to 0010 exactly as the code before this task did."""
    target = directory / "backend-0010"
    skipped = shutil.ignore_patterns("__pycache__", "001[1-9]_*", "00[2-9][0-9]_*")
    shutil.copytree(BACKEND / "app", target / "app", ignore=skipped)
    shutil.copytree(BACKEND / "migrations", target / "migrations", ignore=skipped)
    shutil.copy2(BACKEND / "alembic.ini", target / "alembic.ini")
    return target


def plant(pg: Postgres, database: str) -> tuple[str, dict[str, str]]:
    customer_id = str(uuid.uuid4())
    planted: dict[str, str] = {}
    with connect_to(pg, database) as connection:
        connection.execute(
            "INSERT INTO customer (id, name, country, owner_subject) VALUES (%s, %s, 'PL', %s)",
            (customer_id, "Gospodarstwo K06 402", REP_A),
        )
        for name, (starts_at, ends_at) in PLANTED.items():
            planted[name] = str(uuid.uuid4())
            address = "Pole <i>za</i> lasem" if name == "future" else None
            connection.execute(
                INSERT, (planted[name], customer_id, REP_A, starts_at, ends_at, address)
            )
    return customer_id, planted


@pytest.fixture
def upgraded(pg: Postgres, tmp_path: Path) -> tuple[str, dict[str, str], list[tuple[Any, ...]]]:
    """A database at 0010 holding planted visits, then upgraded to the head; the planted rows as
    they were at 0010."""
    new_database(pg, SIDE)
    code, output = run_migrate(pg, SIDE, tree_as_of_0010(tmp_path))
    assert code == 0, output[-2000:]
    assert versions(pg, SIDE) == ["0010"]
    customer_id, planted = plant(pg, SIDE)
    before = rows_of(pg, SIDE, "SELECT id::text, to_jsonb(v)::text FROM visit v ORDER BY id")
    code, output = run_migrate(pg, SIDE)
    assert code == 0, output[-2000:]
    assert versions(pg, SIDE) == ["0019"]
    return customer_id, planted, before


def side_app(
    make_app: AppFactory,
    browser_for: Callable[[FastAPI], Browser],
    pg: Postgres,
    stub: oidc_stub.Stub,
) -> Crm:
    app = make_app(APP_DB_NAME=SIDE)
    app.state.clock = FakeClock(NOW)
    return Crm(app, pg, stub, browser_for)


def test_k06_the_upgrade_rewrites_no_visit_planted_at_0010(
    pg: Postgres, upgraded: tuple[str, dict[str, str], list[tuple[Any, ...]]]
) -> None:
    _, planted, before = upgraded
    assert len(before) == len(PLANTED)
    assert rows_of(pg, SIDE, ROWS_AS_AT_0010) == before
    assert {(row[1], row[2]) for row in rows_of(pg, SIDE, NEW_COLUMNS)} == {(False, False)}


def test_k06_planted_visits_read_as_before_with_their_state_from_the_clock(
    pg: Postgres,
    stub: oidc_stub.Stub,
    make_app: AppFactory,
    browser_for: Callable[[FastAPI], Browser],
    upgraded: tuple[str, dict[str, str], list[tuple[Any, ...]]],
) -> None:
    _, planted, _ = upgraded
    rep_a = side_app(make_app, browser_for, pg, stub).login(REP_A, ["rep"])
    for name, visit_id in planted.items():
        shown = ok(rep_a.send("GET", f"/api/visits/{visit_id}"))
        assert (shown["state"], shown["moved"]) == (EXPECTED_STATE[name], False), name
    future = ok(rep_a.send("GET", f"/api/visits/{planted['future']}"))
    assert future["own_address"] == "Pole <i>za</i> lasem"


def test_k06_contrast_the_same_row_after_a_cancel_reads_cancelled(
    pg: Postgres,
    stub: oidc_stub.Stub,
    make_app: AppFactory,
    browser_for: Callable[[FastAPI], Browser],
    upgraded: tuple[str, dict[str, str], list[tuple[Any, ...]]],
) -> None:
    _, planted, _ = upgraded
    rep_a = side_app(make_app, browser_for, pg, stub).login(REP_A, ["rep"])
    assert ok(cancel(rep_a, planted["future"]))["state"] == "cancelled"
    assert ok(rep_a.send("GET", f"/api/visits/{planted['future']}"))["state"] == "cancelled"
    [(cancelled,)] = rows_of(
        pg, SIDE, "SELECT cancelled FROM visit WHERE id = %s", (planted["future"],)
    )
    assert cancelled is True


def test_k06_an_insert_naming_no_new_column_stores_neither_moved_nor_cancelled(
    pg: Postgres, upgraded: tuple[str, dict[str, str], list[tuple[Any, ...]]]
) -> None:
    customer_id, _, _ = upgraded
    visit_id = str(uuid.uuid4())
    with connect_to(pg, SIDE) as connection:
        connection.execute(INSERT, (visit_id, customer_id, REP_A, *PLANTED["future"], None))
    assert rows_of(pg, SIDE, "SELECT moved, cancelled FROM visit WHERE id = %s", (visit_id,)) == [
        (False, False)
    ]
