"""EKO-4-03 K-06, second half (ADR-0004 *Expand -> deploy -> contract*; ADR-0002-C13; the Story's
"visits and customers stored by earlier tasks are not rewritten"): revision 0012 only adds the
note storage. Customers, contacts and visits stored at 0011 are upgraded by `migrate` as it runs,
and their rows and their read answers are byte-equal afterwards: the answers keep exactly their
earlier keys and carry no note text, also once a note is written on them. After the upgrade the
note storage exists and accepts a note.

The database is one of its own on the test's server, brought to 0011 by this backend's tree with
revision 0012 and every later one left out. The application is the shipped `create_app()` on that
database, before and after the upgrade (the schema revision check runs in `serve` and `worker`,
not in the factory). Runtime, on real PostgreSQL and the OIDC stub; every value is synthetic.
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
from tests.runtime.eko403.conftest import add_to_customer, add_to_visit, added
from tests.runtime.upgrade_reference import head_twin
from tests.support import oidc_stub
from tests.support.pg_instance import BACKEND, Postgres

pytestmark = pytest.mark.runtime

TWIN = "eko403_k06_side_twin"
SIDE = "eko403_k06_side"
NOW = datetime(2026, 11, 30, 12, 0, tzinfo=UTC)
TEXT_MARKER = "Notatka-k06u403-zażółć"
ROWS = {
    "customer": "SELECT id::text, to_jsonb(t)::text FROM customer t ORDER BY id",
    "customer_contact": "SELECT id::text, to_jsonb(t)::text FROM customer_contact t ORDER BY id",
    # Revision 0017 (EKO-5-03) adds `awaiting_decision`, `false` on every row it finds.
    "visit": "SELECT id::text, (to_jsonb(t) - 'awaiting_decision')::text FROM visit t ORDER BY id",
}


def tree_as_of_0011(directory: Path) -> Path:
    """This backend with revision 0012 and every later one left out, so its `migrate` brings a
    database to 0011 exactly as the code before this task did."""
    target = directory / "backend-0011"
    skipped = shutil.ignore_patterns("__pycache__", "001[2-9]_*", "00[2-9][0-9]_*")
    shutil.copytree(BACKEND / "app", target / "app", ignore=skipped)
    shutil.copytree(BACKEND / "migrations", target / "migrations", ignore=skipped)
    shutil.copy2(BACKEND / "alembic.ini", target / "alembic.ini")
    return target


def plant(pg: Postgres) -> dict[str, str]:
    """A customer with a contact and an address, a plain one, and visits at 0011: a future one
    with its own address, a cancelled one and a Moved one."""
    ids = {name: str(uuid.uuid4()) for name in ("customer", "plain", "contact")}
    ids |= {name: str(uuid.uuid4()) for name in ("future", "cancelled", "moved")}
    with connect_to(pg, SIDE) as connection:
        connection.execute(
            "INSERT INTO customer (id, name, country, owner_subject, street, town) "
            "VALUES (%s, %s, 'PL', %s, %s, %s)",
            (ids["customer"], "Gospodarstwo K06 <b>403</b>", REP_A, "ul. Łąkowa 3", "Żnin"),
        )
        connection.execute(
            "INSERT INTO customer (id, name, country, owner_subject) VALUES (%s, %s, 'PL', %s)",
            (ids["plain"], "Ferma K06 403", REP_A),
        )
        connection.execute(
            "INSERT INTO customer_contact (id, customer_id, position, kind, value, note, "
            "is_primary) VALUES (%s, %s, 0, 'phone', '+48601040306', 'biuro', true)",
            (ids["contact"], ids["customer"]),
        )
        for name, moved, cancelled, address in (
            ("future", False, False, "Pole za lasem"),
            ("cancelled", False, True, None),
            ("moved", True, False, None),
        ):
            connection.execute(
                "INSERT INTO visit (id, customer_id, owner_subject, starts_at, ends_at, "
                "own_address, moved, cancelled) VALUES (%s, %s, %s, %s, %s, %s, %s, %s)",
                (
                    ids[name],
                    ids["customer"],
                    REP_A,
                    datetime(2026, 12, 1, 9, 0, tzinfo=UTC),
                    datetime(2026, 12, 1, 10, 0, tzinfo=UTC),
                    address,
                    moved,
                    cancelled,
                ),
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
        "plain": rep_a.send("GET", f"/api/customers/{ids['plain']}"),
        "customers": rep_a.send("GET", "/api/customers"),
        "visits": rep_a.send("GET", "/api/visits"),
        **{
            name: rep_a.send("GET", f"/api/visits/{ids[name]}")
            for name in ("future", "cancelled", "moved")
        },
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
    code, output = run_migrate(pg, SIDE, tree_as_of_0011(tmp_path))
    assert code == 0, output[-2000:]
    assert versions(pg, SIDE) == ["0011"]
    ids = plant(pg)
    # The pre-upgrade snapshot, by SQL (D-5 on #329): head code is not run on the old revision.
    rows = {table: rows_of(pg, SIDE, query) for table, query in ROWS.items()}
    assert rows_of(pg, SIDE, "SELECT to_regclass('note')::text") == [(None,)]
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


def test_k06_the_upgrade_rewrites_no_customer_contact_or_visit(
    upgraded: tuple[Upgraded, Browser],
) -> None:
    state, _ = upgraded
    assert all(state.rows.values()), "nothing planted: the comparison would be vacuous"
    for table, query in ROWS.items():
        assert rows_of(state.pg, SIDE, query) == state.rows[table], table


def test_k06_visits_and_customers_read_byte_equal_after_the_upgrade(
    upgraded: tuple[Upgraded, Browser],
) -> None:
    state, rep_a = upgraded
    assert {name: comparable(r) for name, r in reads(rep_a, state.ids).items()} == state.answers


def test_k06_contrast_the_note_storage_exists_and_accepts_a_note_that_no_other_answer_carries(
    upgraded: tuple[Upgraded, Browser],
) -> None:
    state, rep_a = upgraded
    on_customer = added(add_to_customer(rep_a, state.ids["customer"], {"text": TEXT_MARKER}))
    on_visit = added(add_to_visit(rep_a, state.ids["future"], {"text": TEXT_MARKER}))
    assert on_customer["text"] == on_visit["text"] == TEXT_MARKER
    assert len(rows_of(state.pg, SIDE, "SELECT id FROM note")) == 2
    after = reads(rep_a, state.ids)
    for name, response in after.items():
        assert TEXT_MARKER not in response.text, name
    assert {name: comparable(r) for name, r in after.items()} == state.answers
    for table, query in ROWS.items():
        assert rows_of(state.pg, SIDE, query) == state.rows[table], table
