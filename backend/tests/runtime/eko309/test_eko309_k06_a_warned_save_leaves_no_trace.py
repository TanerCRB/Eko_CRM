"""EKO-3-09 K-06 (PRH-5, ADR-0005-C3; A-4 B): a warned save leaves no trace beyond its own
customer: no other row written or changed, no new table, column, index, extension or revision,
and no value of the saved or the matched customer in any log line.

The carrier is capability row 74's: PostgreSQL started with the released `compose.yaml`
`postgres` command, the backend in-process with every logger at DEBUG (root, `app`, `uvicorn`,
`fastapi`, `starlette`, `sqlalchemy`, `psycopg`), `sqlalchemy.engine` and its children included.
The captured saves are the rep's and the manager's warned create and edit, and the K-05 (d)
fault path in both its forms.

Contrast: the same warned save against a server that logs every statement with its parameters
(`log_statement=all`, `log_parameter_max_length=-1`, `log_error_verbosity=default`: the released
command logs no parameter and drops every DETAIL line) writes the marker into the PostgreSQL log,
so the capture is live; the saved customer's own row does appear or change, so the row
comparison sees writes.
"""

import logging
import unicodedata
from collections.abc import Callable, Iterator
from typing import Any

import pytest
from fastapi import FastAPI
from psycopg import sql

from tests.runtime.eko201.conftest import AppFactory, Browser
from tests.runtime.eko301.conftest import MANAGER, REP_A, REP_AND_MANAGER, REP_B, Crm
from tests.runtime.eko303.test_eko303_k06_no_nip_in_any_log import LogWindow, release_command
from tests.runtime.eko304.test_eko304_k06_literal_input_no_echo import (
    backend_records,
    logged_text,
)
from tests.runtime.eko305.conftest import edit, snapshot
from tests.runtime.eko309.conftest import (
    LookupFault,
    body,
    create,
    created,
    email,
    entries_by_id,
    phone,
)
from tests.runtime.lab import SHIPPED_HEAD
from tests.support import log_lines as ll
from tests.support import oidc_stub
from tests.support.pg_instance import Postgres, postgres

pytestmark = pytest.mark.runtime

NAME = "Żaneta Znacznikowa"
TOWN = "Znacznikowo Śląskie"
PHONE_MARKER = "+48601309601"
EMAIL_MARKER = "znacznik-k06@farm.example.invalid"
X_STREET, X_NOTE, X_PHONE = "ul. Znacznikowa 96", "Notatka Znacznik", "+48601309602"
MARKERS = (
    NAME,
    unicodedata.normalize("NFD", NAME),
    TOWN,
    unicodedata.normalize("NFD", TOWN),
    PHONE_MARKER,
    PHONE_MARKER.removeprefix("+48"),
    EMAIL_MARKER,
    X_STREET,
    X_NOTE,
    X_PHONE,
)
LOGGERS = ("app", "uvicorn", "fastapi", "starlette", "sqlalchemy", "psycopg")
ENGINE_LOGGER = "sqlalchemy.engine"
CUSTOMER_COLUMNS = [
    "id",
    "name",
    "country",
    "owner_subject",
    "street",
    "postal_code",
    "town",
    "voivodeship",
    "county",
    "nip",
    "foreign_tax_id",
    "dataset_key",
    "archived_at",
]
CONTACT_COLUMNS = ["id", "customer_id", "position", "kind", "value", "note", "is_primary"]


@pytest.fixture(scope="module")
def pg() -> Iterator[Postgres]:
    """This module's server: the released command, not the carriers' default one."""
    with postgres(release_command()) as instance:
        yield instance


@pytest.fixture(scope="module")
def contrast_pg() -> Iterator[Postgres]:
    changed = {"log_statement": "all", "log_parameter_max_length": "-1"}
    with postgres(release_command(**changed, log_error_verbosity="default")) as instance:
        yield instance


def every_logger_captured(caplog: pytest.LogCaptureFixture) -> None:
    """Every listed logger at DEBUG, `sqlalchemy.engine` included: its statements, their
    parameters hidden by `hide_parameters`, and its result-row records."""
    caplog.set_level(logging.DEBUG)
    for name in [*logging.root.manager.loggerDict, *LOGGERS]:
        if name.split(".")[0] in LOGGERS:
            caplog.set_level(logging.DEBUG, logger=name)
    caplog.clear()


def matching(name: str = NAME) -> dict[str, Any]:
    """Matches X on every rule: its phone, its e-mail, and its name in its town."""
    decomposed = unicodedata.normalize("NFD", name)
    return body(decomposed, TOWN, phone("(601) 309 601"), email(EMAIL_MARKER))


def x_body() -> dict[str, Any]:
    return body(
        NAME,
        TOWN,
        phone(PHONE_MARKER, X_NOTE),
        email(EMAIL_MARKER.upper()),
        phone(X_PHONE),
        street=X_STREET,
    )


def table_counts(pg: Postgres) -> dict[str, int]:
    counts = {}
    with pg.connect() as connection:
        tables = connection.execute(
            "SELECT tablename FROM pg_tables WHERE schemaname = 'public' ORDER BY tablename"
        ).fetchall()
        for (table,) in tables:
            query = sql.SQL("SELECT count(*) FROM {}").format(sql.Identifier(table))
            row = connection.execute(query).fetchone()
            assert row is not None
            counts[table] = row[0]
    return counts


def leaves_only_its_own_trace(crm: Crm, send: Callable[[], Any], target: str | None) -> str:
    """Runs a warned save; every other customer and contact row is byte-identical, and each table
    changes only by the saved customer and its contacts. Returns the saved identifier."""
    before, counts = snapshot(crm), table_counts(crm.pg)
    response = send()
    assert response.status_code in (200, 201), response.text[:300]
    assert entries_by_id(response)
    saved: str = response.json()["id"]
    after = snapshot(crm)
    rows_before, contacts_before = before
    rows_after, contacts_after = after
    assert {k: v for k, v in rows_after.items() if k != saved} == {
        k: v for k, v in rows_before.items() if k != saved
    }
    assert {k: v for k, v in contacts_after.items() if k != saved} == {
        k: v for k, v in contacts_before.items() if k != saved
    }
    assert rows_after[saved] != rows_before.get(saved), "the saved customer's row is unchanged"
    sent_contacts = len(contacts_after[saved])
    held_contacts = len(contacts_before.get(saved, []))
    expected = {
        **counts,
        "customer": counts["customer"] + (1 if target is None else 0),
        "customer_contact": counts["customer_contact"] + sent_contacts - held_contacts,
    }
    assert table_counts(crm.pg) == expected
    return saved


def warned_creates(crm: Crm, callers: dict[str, Browser]) -> None:
    leaves_only_its_own_trace(crm, lambda: create(callers["rep_a"], matching()), None)
    leaves_only_its_own_trace(crm, lambda: create(callers["manager"], matching()), None)


def warned_edits(crm: Crm, callers: dict[str, Browser]) -> None:
    y = created(callers["rep_a"], body("Gospodarstwo Igrek", "Opole", phone("+48601309611")))
    z = created(callers["rep_b"], body("Gospodarstwo Zet", "Nysa", phone("+48601309612")))
    leaves_only_its_own_trace(crm, lambda: edit(callers["rep_a"], y, matching()), y)
    leaves_only_its_own_trace(crm, lambda: edit(callers["manager_only"], z, matching()), z)


def failed_lookups(crm: Crm, callers: dict[str, Browser]) -> None:
    fault = LookupFault(crm.app.state.database.engine, crm.pg)
    try:
        for mode in ("database", "process"):
            fault.mode = mode
            answer = create(callers["rep_a"], matching())
            fault.release()
            assert answer.status_code == 201, answer.text[:300]
        assert fault.fired == 2
    finally:
        fault.remove()


def logins(crm: Crm) -> dict[str, Browser]:
    return {
        "rep_a": crm.login(REP_A, ["rep"]),
        "rep_b": crm.login(REP_B, ["rep"]),
        "manager": crm.login(REP_AND_MANAGER, ["rep", "manager"]),
        "manager_only": crm.login(MANAGER, ["manager"]),
    }


def captured(
    crm: Crm, caplog: pytest.LogCaptureFixture, saves: Callable[[Crm, dict[str, Browser]], None]
) -> tuple[list[logging.LogRecord], str]:
    """The backend records and the PostgreSQL log lines of `saves`, every logger at DEBUG."""
    callers = logins(crm)
    created(callers["rep_a"], x_body())
    window = LogWindow(crm.pg)
    every_logger_captured(caplog)
    saves(crm, callers)
    records = backend_records(caplog.records)
    assert records, "no backend record: the capture would be vacuous"
    statements = [r.getMessage() for r in records if r.name.startswith(ENGINE_LOGGER)]
    # The lookup's own SQL text is captured, so a value interpolated into it would be seen.
    assert any(" AS name_and_town" in s for s in statements), "the lookup was not captured"
    postgres_log = window.text()
    assert "connection authorized" in postgres_log, "the window holds no line at all"
    return records, postgres_log


def test_k06_no_value_reaches_a_log_from_a_warned_create_and_no_other_row_changes(
    crm: Crm, caplog: pytest.LogCaptureFixture
) -> None:
    records, postgres_log = captured(crm, caplog, warned_creates)
    assert ll.leaks(logged_text(records), *MARKERS) == []
    assert ll.leaks(postgres_log, *MARKERS) == []


def test_k06_no_value_reaches_a_log_from_a_warned_edit_and_no_other_row_changes(
    crm: Crm, caplog: pytest.LogCaptureFixture
) -> None:
    records, postgres_log = captured(crm, caplog, warned_edits)
    assert ll.leaks(logged_text(records), *MARKERS) == []
    assert ll.leaks(postgres_log, *MARKERS) == []


def test_k06_a_failed_lookup_logs_its_error_type_only_and_no_value(
    crm: Crm, caplog: pytest.LogCaptureFixture
) -> None:
    records, postgres_log = captured(crm, caplog, failed_lookups)
    assert [r.getMessage() for r in records if r.levelno >= logging.WARNING] == [
        "customer storage unavailable: OperationalError",
        "likely-duplicate lookup failed; the save is answered without it",
    ] * 2
    assert ll.leaks(logged_text(records), *MARKERS) == []
    assert ll.leaks(postgres_log, *MARKERS) == []


def test_k06_contrast_a_server_logging_statements_and_their_parameters_writes_the_marker(
    make_app: AppFactory,
    browser_for: Callable[[FastAPI], Browser],
    stub: oidc_stub.Stub,
    contrast_pg: Postgres,
) -> None:
    contrast = Crm(make_app(APP_DB_PORT=str(contrast_pg.port)), contrast_pg, stub, browser_for)
    rep_a = contrast.login(REP_A, ["rep"])
    created(rep_a, x_body())
    window = LogWindow(contrast_pg)
    response = create(rep_a, matching())
    assert entries_by_id(response)
    assert ll.leaks(window.text(), PHONE_MARKER, EMAIL_MARKER, TOWN) != []


def columns(pg: Postgres, table: str) -> list[str]:
    rows = pg.rows(
        "SELECT column_name FROM information_schema.columns "
        "WHERE table_schema = 'public' AND table_name = %s ORDER BY ordinal_position",
        (table,),
    )
    return [str(name) for (name,) in rows]


def test_k06_no_revision_table_column_index_or_extension_is_added(crm: Crm) -> None:
    # Main's head, not EKO-3-09's: a later revision bumps SHIPPED_HEAD; EKO-3-09 adds none (#286).
    assert crm.pg.rows("SELECT version_num FROM alembic_version") == [(SHIPPED_HEAD,)]
    assert columns(crm.pg, "customer") == CUSTOMER_COLUMNS
    assert columns(crm.pg, "customer_contact") == CONTACT_COLUMNS
    assert (
        crm.pg.rows(
            "SELECT table_name, column_name FROM information_schema.columns "
            "WHERE table_schema = 'public' AND column_name LIKE %s",
            ("%\\_match\\_key",),
        )
        == []
    )
    assert crm.pg.rows("SELECT extname FROM pg_extension ORDER BY extname") == [("plpgsql",)]
    indexes = crm.pg.rows(
        "SELECT indexname FROM pg_indexes WHERE schemaname = 'public' "
        "AND tablename IN ('customer', 'customer_contact') ORDER BY indexname"
    )
    assert sorted(str(name) for (name,) in indexes) == [
        "ix_customer_owner_subject",
        "pk_customer",
        "pk_customer_contact",
        "uq_customer_contact_customer_id",
        "uq_customer_contact_one_primary",
        "uq_customer_dataset_key",
        "uq_customer_nip",
    ]
    tables = crm.pg.rows("SELECT tablename FROM pg_tables WHERE schemaname = 'public' ORDER BY 1")
    assert sorted(str(name) for (name,) in tables) == [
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
