"""EKO-3-12 K-06: the protection changes what a log record carries, never an answer or a stored row.
The same reads (K-01's single read, archived read and list; K-02's reps list and visit read, an
edit's read-back) are answered byte-equal, the correlation header aside, by the application with
the protection on and by the same application built with only the protection off; every row of
every table is byte-identical after the reads; the Alembic head, the revision files and the
schema's tables, columns and indexes are those shipped.

Contrast: the protection-off answers carry the markers, so equality means the protected answers
carry them too; a create sent between two snapshots makes the snapshots differ, so the
comparison sees writes.
"""

import unicodedata
from collections.abc import Callable
from typing import Any

import pytest
from fastapi import FastAPI
from psycopg import sql

from app.data import database as database_module
from tests.runtime.eko201.conftest import AppFactory, Browser, FakeClock
from tests.runtime.eko301.conftest import CUSTOMERS, REP_A, REP_B, Crm, customer_url
from tests.runtime.eko305.conftest import answer
from tests.runtime.eko312.conftest import (
    FULL_NAME,
    LONG_NOTE,
    MANAGER_312,
    OWN_ADDRESS,
    PHONE_STORED,
    REP_312,
    REPS,
    STAFF_NAME,
    STREET,
    VISITS,
    full_body,
    ok,
    plant_low_customers,
)
from tests.runtime.lab import SHIPPED_HEAD, SHIPPED_TREE
from tests.support.eko302_nip import valid_nip
from tests.support.pg_instance import BACKEND, Postgres

pytestmark = [pytest.mark.runtime, pytest.mark.usefixtures("clean_copies")]

SHIPPED_TABLES = [
    "action",
    "action_status_change",
    "alembic_version",
    "app_session",
    "background_job",
    "calendar_event",
    "calendar_link",
    "calendar_link_transaction",
    "customer",
    "customer_contact",
    "login_transaction",
    "note",
    "schema_revision_lineage",
    "staff_display_name",
    "visit",
    "visit_calendar_sync",
    "visit_calendar_transfer",
]


def every_row(pg: Postgres) -> dict[str, list[str]]:
    """Every row of every table outside the system schemas, as text, in a stable order."""
    tables = pg.rows(
        "SELECT schemaname, tablename FROM pg_tables "
        "WHERE schemaname NOT IN ('pg_catalog', 'information_schema') ORDER BY 1, 2"
    )
    found = {}
    with pg.connect() as connection:
        for schema, table in tables:
            query = sql.SQL("SELECT to_jsonb(t)::text FROM {} t").format(
                sql.Identifier(schema, table)
            )
            found[f"{schema}.{table}"] = sorted(str(r[0]) for r in connection.execute(query))
    return found


def schema_objects(pg: Postgres) -> list[tuple[Any, ...]]:
    columns = pg.rows(
        "SELECT table_name, column_name, data_type FROM information_schema.columns "
        "WHERE table_schema = 'public' ORDER BY 1, 2"
    )
    indexes = pg.rows(
        "SELECT tablename, indexname, indexdef FROM pg_indexes WHERE schemaname = 'public' "
        "ORDER BY 1, 2"
    )
    return [*columns, *indexes]


class World:
    """The stored customers, visit and staff copies both applications read."""

    def __init__(self, crm: Crm) -> None:
        crm.stub.access_overrides = {"name": STAFF_NAME}
        self.staff_rep = crm.login(REP_312, ["rep"])
        crm.stub.access_overrides = {"name": "Synthetic Manager"}
        self.manager = crm.login(MANAGER_312, ["manager"])
        crm.stub.access_overrides = {}
        self.rep_a = crm.login(REP_A, ["rep"])
        self.rep_b = crm.login(REP_B, ["rep"])
        plant_low_customers(crm.pg, REP_A)
        self.full = ok(self.rep_a.send("POST", CUSTOMERS, json=full_body()), 201).json()["id"]
        self.archived = ok(
            self.rep_a.send(
                "POST", CUSTOMERS, json=full_body("Archiwum Znacznik", valid_nip(312_101))
            ),
            201,
        ).json()["id"]
        ok(self.rep_a.send("POST", f"{customer_url(self.archived)}/archive"))
        ok(self.rep_b.send("POST", CUSTOMERS, json={"name": "Jedyny Znacznik"}), 201)
        visit = {
            "customer_id": self.full,
            "start": {"date": "2026-11-30", "time": "10:00"},
            "end": {"date": "2026-11-30", "time": "11:00"},
            "own_address": OWN_ADDRESS,
        }
        self.visit = ok(self.rep_a.send("POST", VISITS, json=visit), 201).json()["id"]

    def reads(self, as_browser: Callable[[Browser], Browser]) -> dict[str, Any]:
        rep_a, rep_b, manager = (as_browser(b) for b in (self.rep_a, self.rep_b, self.manager))
        return {
            "read": answer(rep_a.send("GET", customer_url(self.full))),
            "read-archived": answer(rep_a.send("GET", customer_url(self.archived))),
            "list-many": answer(rep_a.send("GET", CUSTOMERS)),
            "list-one": answer(rep_b.send("GET", CUSTOMERS)),
            "reps": answer(manager.send("GET", REPS)),
            "visit": answer(rep_a.send("GET", f"{VISITS}/{self.visit}")),
        }

    def edit(self, as_browser: Callable[[Browser], Browser]) -> Any:
        return answer(as_browser(self.rep_a).send("PUT", customer_url(self.full), json=full_body()))


@pytest.fixture
def two_apps(
    crm: Crm,
    make_app: AppFactory,
    browser_for: Callable[[FastAPI], Browser],
    clock: FakeClock,
    monkeypatch: pytest.MonkeyPatch,
) -> tuple[Callable[[Browser], Browser], Callable[[Browser], Browser]]:
    """A browser's session in the protected application (`crm`'s) and in the same application
    built with only the protection off; both on the same server and session key."""
    with monkeypatch.context() as scoped:
        scoped.setattr(database_module, "hide_result_rows", lambda engine: None)
        bare = make_app()
    bare.state.clock = clock

    def on(app: FastAPI) -> Callable[[Browser], Browser]:
        def holding(browser: Browser) -> Browser:
            moved = browser_for(app)
            moved.jar = dict(browser.jar)
            return moved

        return holding

    return on(crm.app), on(bare)


def test_k06_answers_and_rows_are_the_same_with_the_protection_on_and_off(
    crm: Crm, two_apps: tuple[Callable[[Browser], Browser], Callable[[Browser], Browser]]
) -> None:
    protected, unprotected = two_apps
    world = World(crm)
    before = every_row(crm.pg)
    on = world.reads(protected)
    off = world.reads(unprotected)
    assert every_row(crm.pg) == before
    assert on == off
    for name, (status, _, _) in on.items():
        assert status == 200, name
    assert world.edit(protected) == world.edit(unprotected)
    body = off["read"][1].decode("utf-8")
    for marker in (unicodedata.normalize("NFC", FULL_NAME), STREET.replace("\\", "\\\\"),
                   PHONE_STORED, LONG_NOTE):  # fmt: skip
        assert marker in body
    assert STAFF_NAME in off["reps"][1].decode("utf-8")
    assert OWN_ADDRESS in off["visit"][1].decode("utf-8")


def test_k06_contrast_a_create_between_two_snapshots_is_seen(crm: Crm) -> None:
    rep = crm.login(REP_A, ["rep"])
    before = every_row(crm.pg)
    ok(rep.send("POST", CUSTOMERS, json={"name": "Gospodarstwo Kontrastowe"}), 201)
    assert every_row(crm.pg) != before


def test_k06_no_revision_table_column_or_index_is_added(crm: Crm) -> None:
    before = schema_objects(crm.pg)
    World(crm).reads(lambda browser: browser)
    assert schema_objects(crm.pg) == before
    assert crm.pg.rows("SELECT version_num FROM alembic_version") == [(SHIPPED_HEAD,)]
    versions = sorted(p.name[:4] for p in (BACKEND / "migrations" / "versions").glob("*.py"))
    assert versions == list(SHIPPED_TREE)
    tables = crm.pg.rows("SELECT tablename FROM pg_tables WHERE schemaname = 'public' ORDER BY 1")
    assert [str(name) for (name,) in tables] == SHIPPED_TABLES
