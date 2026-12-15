"""EKO-4-04 K-07, second half (ADR-0004 *Expand -> deploy -> contract*; ADR-0002-C13; the Story's
"notes, visits and customers stored by earlier tasks are not rewritten"): revision 0013 only adds
the action storage. Customers, contacts, visits and notes stored at 0012 are upgraded by `migrate`
as it runs, and their rows and their read answers are byte-equal afterwards: the answers keep
exactly their earlier keys and carry no action text, also once an action is created from a note.

The database is one of its own on the test's server, brought to 0012 by this backend's tree with
revision 0013 and every later one left out. The application is the shipped `create_app()` on that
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
from tests.runtime.eko404.conftest import body, create, created
from tests.runtime.upgrade_reference import head_twin
from tests.support import oidc_stub
from tests.support.pg_instance import BACKEND, Postgres

pytestmark = pytest.mark.runtime

TWIN = "eko404_k07_side_twin"
SIDE = "eko404_k07_side"
NOW = datetime(2026, 12, 1, 12, 0, tzinfo=UTC)
TEXT_MARKER = "Akcja-k07u404-zażółć"
ROWS = {
    "customer": "SELECT id::text, to_jsonb(t)::text FROM customer t ORDER BY id",
    "customer_contact": "SELECT id::text, to_jsonb(t)::text FROM customer_contact t ORDER BY id",
    # Revision 0017 (EKO-5-03) adds `awaiting_decision`, `false` on every row it finds.
    "visit": "SELECT id::text, (to_jsonb(t) - 'awaiting_decision')::text FROM visit t ORDER BY id",
    "note": "SELECT id::text, to_jsonb(t)::text FROM note t ORDER BY id",
}


def tree_as_of_0012(directory: Path) -> Path:
    """This backend with revision 0013 and every later one left out, so its `migrate` brings a
    database to 0012 exactly as the code before this task did."""
    target = directory / "backend-0012"
    skipped = shutil.ignore_patterns("__pycache__", "001[3-9]_*", "00[2-9][0-9]_*")
    shutil.copytree(BACKEND / "app", target / "app", ignore=skipped)
    shutil.copytree(BACKEND / "migrations", target / "migrations", ignore=skipped)
    shutil.copy2(BACKEND / "alembic.ini", target / "alembic.ini")
    return target


def plant(pg: Postgres) -> dict[str, str]:
    """At 0012: a customer with a contact and an address, a visit with its own address, a note on
    that visit and a customer-level note by the manager."""
    names = ("customer", "contact", "visit", "visit_note", "customer_note")
    ids = {name: str(uuid.uuid4()) for name in names}
    with connect_to(pg, SIDE) as connection:
        connection.execute(
            "INSERT INTO customer (id, name, country, owner_subject, street, town) "
            "VALUES (%s, %s, 'PL', %s, %s, %s)",
            (ids["customer"], "Gospodarstwo K07 <b>404</b>", REP_A, "ul. Polna 4", "Żnin"),
        )
        connection.execute(
            "INSERT INTO customer_contact (id, customer_id, position, kind, value, note, "
            "is_primary) VALUES (%s, %s, 0, 'phone', '+48601040407', 'biuro', true)",
            (ids["contact"], ids["customer"]),
        )
        connection.execute(
            "INSERT INTO visit (id, customer_id, owner_subject, starts_at, ends_at, "
            "own_address, moved, cancelled) VALUES (%s, %s, %s, %s, %s, %s, false, false)",
            (
                ids["visit"],
                ids["customer"],
                REP_A,
                datetime(2026, 12, 2, 9, 0, tzinfo=UTC),
                datetime(2026, 12, 2, 10, 0, tzinfo=UTC),
                "Pole za lasem",
            ),
        )
        for name, visit_id, author, by_manager in (
            ("visit_note", ids["visit"], REP_A, False),
            ("customer_note", None, REP_A, False),
        ):
            connection.execute(
                "INSERT INTO note (id, customer_id, visit_id, author_subject, text, by_manager, "
                "created_at) VALUES (%s, %s, %s, %s, %s, %s, '2026-11-30T09:00:00Z')",
                (ids[name], ids["customer"], visit_id, author, f"Notatka {name}", by_manager),
            )
    return ids


def side_app(
    make_app: AppFactory,
    browser_for: Callable[[FastAPI], Browser],
    pg: Postgres,
    stub: oidc_stub.Stub,
    database: str = SIDE,
) -> Crm:
    app = make_app(APP_DB_NAME=database)
    app.state.clock = FakeClock(NOW)
    return Crm(app, pg, stub, browser_for)


def comparable(response: httpx.Response) -> tuple[int, bytes, list[tuple[str, str]]]:
    headers = sorted((k.lower(), v) for k, v in response.headers.multi_items())
    return response.status_code, response.content, [h for h in headers if h[0] != CORRELATION]


def reads(rep_a: Browser, ids: dict[str, str]) -> dict[str, httpx.Response]:
    return {
        "customer": rep_a.send("GET", f"/api/customers/{ids['customer']}"),
        "customers": rep_a.send("GET", "/api/customers"),
        "visits": rep_a.send("GET", "/api/visits"),
        "visit": rep_a.send("GET", f"/api/visits/{ids['visit']}"),
        "visit_notes": rep_a.send("GET", f"/api/visits/{ids['visit']}/notes"),
        "customer_notes": rep_a.send("GET", f"/api/customers/{ids['customer']}/notes"),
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
    code, output = run_migrate(pg, SIDE, tree_as_of_0012(tmp_path))
    assert code == 0, output[-2000:]
    assert versions(pg, SIDE) == ["0012"]
    ids = plant(pg)
    # The pre-upgrade snapshot, by SQL (D-5 on #329): head code is not run on the old revision.
    rows = {table: rows_of(pg, SIDE, query) for table, query in ROWS.items()}
    assert rows_of(pg, SIDE, "SELECT to_regclass('action')::text") == [(None,)]
    code, output = run_migrate(pg, SIDE)
    assert code == 0, output[-2000:]
    assert versions(pg, SIDE) == ["0017"]
    # The reference: the same rows, restored into a database of their own at head.
    head_twin(pg, TWIN, rows)
    reference = side_app(make_app, browser_for, pg, stub, TWIN).login(REP_A, ["rep"])
    answers = {name: comparable(r) for name, r in reads(reference, ids).items()}
    assert all(a[0] == 200 for a in answers.values()), {k: a[0] for k, a in answers.items()}
    rep_a = side_app(make_app, browser_for, pg, stub).login(REP_A, ["rep"])
    yield Upgraded(pg, ids, rows, answers), rep_a


def test_k07_the_upgrade_rewrites_no_customer_contact_visit_or_note(
    upgraded: tuple[Upgraded, Browser],
) -> None:
    state, _ = upgraded
    assert all(state.rows.values()), "nothing planted: the comparison would be vacuous"
    for table, query in ROWS.items():
        assert rows_of(state.pg, SIDE, query) == state.rows[table], table


def test_k07_customers_visits_and_notes_read_byte_equal_after_the_upgrade(
    upgraded: tuple[Upgraded, Browser],
) -> None:
    state, rep_a = upgraded
    assert {name: comparable(r) for name, r in reads(rep_a, state.ids).items()} == state.answers


def test_k07_the_upgrade_adds_exactly_the_two_action_tables(
    upgraded: tuple[Upgraded, Browser],
) -> None:
    state, _ = upgraded
    tables = rows_of(
        state.pg,
        SIDE,
        "SELECT table_name::text FROM information_schema.tables WHERE table_schema = 'public' "
        "AND table_name LIKE 'action%%' ORDER BY 1",
    )
    assert tables == [("action",), ("action_status_change",)]


def test_k07_contrast_an_action_is_stored_and_no_other_answer_carries_its_text(
    upgraded: tuple[Upgraded, Browser],
) -> None:
    state, rep_a = upgraded
    for note in ("visit_note", "customer_note"):
        shown = created(create(rep_a, body(state.ids[note], TEXT_MARKER)))
        assert shown["description"] == TEXT_MARKER
    assert len(rows_of(state.pg, SIDE, "SELECT id FROM action")) == 2
    after = reads(rep_a, state.ids)
    for name, response in after.items():
        assert TEXT_MARKER not in response.text, name
    assert {name: comparable(r) for name, r in after.items()} == state.answers
    for table, query in ROWS.items():
        assert rows_of(state.pg, SIDE, query) == state.rows[table], table
