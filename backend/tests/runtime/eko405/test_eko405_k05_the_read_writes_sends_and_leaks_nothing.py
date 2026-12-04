"""EKO-4-05 K-05, server half (ACT-4 "in the app only", brief non-goal 12; ACC-8, PRH-4, PRH-5;
ADR-0005 PD-C3, *What may appear in logs*; the draft addendum's ADR-0005 text): a reminders read,
successful or refused, changes no row of any application table, opens no outbound connection,
stores nothing as seen, dismissed or reminded, and puts no action description in a log line, an
error body, a header or a URL.

The reads are K-03's, by every caller, the administrator-only, role-less and session-less ones
included. Around them: every row of every application table, the outbound-connection recorder of
EKO-4-01 K-07 and every in-process logger at DEBUG. Runtime, on real PostgreSQL and the OIDC stub;
every value is synthetic.
"""

import httpx
import pytest
from psycopg import sql

from tests.runtime.eko303.test_eko303_k06_no_nip_in_any_log import every_logger_at_debug
from tests.runtime.eko304.test_eko304_k06_literal_input_no_echo import (
    backend_records,
    logged_text,
)
from tests.runtime.eko401.test_eko401_k07_writes_only_the_visit_no_call_no_value_in_logs import (
    Outbound,
    application_tables,
    outbound,
)
from tests.runtime.eko404.conftest import DONE, change, change_rows, ok, raw_action
from tests.runtime.eko405.conftest import TEXT_MARKER, TEXT_MARKERS, World, reminders
from tests.support import log_lines as ll
from tests.support.pg_instance import Postgres

pytestmark = pytest.mark.runtime

__all__ = ["outbound"]

# What a stored "seen", "dismissed" or "reminded" state would be named in a table or column.
READ_STATE_WORDS = ("seen", "dismiss", "remind", "notif", "last_read", "read_at", "shown")
# Query values a careless read could log or echo, each carrying the description marker.
QUERIES = ({"q": TEXT_MARKER}, {"description": TEXT_MARKER}, {"today": TEXT_MARKER})


def every_row(pg: Postgres) -> dict[str, list[str]]:
    """Every row of every application table, each as its text: actions, history, notes, visits,
    customers, contacts, sessions and the staff copies."""
    rows = {}
    with pg.connect() as connection:
        for table in application_tables(pg):
            query = sql.SQL("SELECT to_jsonb(t)::text FROM {} t ORDER BY 1").format(
                sql.Identifier(table)
            )
            rows[table] = [row[0] for row in connection.execute(query).fetchall()]
    return rows


def every_read(world: World) -> list[httpx.Response]:
    """K-03's reads by every caller, refused ones included, then each with query values that
    carry the description marker."""
    browsers = [*world.callers.values(), *(b for b, _ in world.refused.values())]
    answers = [reminders(browser) for browser in browsers]
    answers += [reminders(browser, **query) for browser in browsers for query in QUERIES]
    return answers


def test_k05_a_reminders_read_changes_no_row_of_any_table(world: World) -> None:
    before = every_row(world.crm.pg)
    assert {"action", "action_status_change", "note", "customer", "app_session"} <= set(before)
    assert world.a1 in "".join(before["action"])
    answers = every_read(world)
    assert {r.status_code for r in answers} == {200, 401, 403}
    assert every_row(world.crm.pg) == before


def test_k05_contrast_an_accepted_status_change_does_change_the_row_and_the_history(
    world: World,
) -> None:
    row, history = raw_action(world.crm.pg, world.a1), change_rows(world.crm.pg, world.a1)
    assert {r.status_code for r in every_read(world)} == {200, 401, 403}
    assert (raw_action(world.crm.pg, world.a1), change_rows(world.crm.pg, world.a1)) == (
        row,
        history,
    )
    assert ok(change(world.rep_a, world.a1, DONE))["status"] == DONE
    assert raw_action(world.crm.pg, world.a1) != row
    assert len(change_rows(world.crm.pg, world.a1)) == len(history) + 1


def test_k05_no_outbound_connection_is_opened_by_a_reminders_read(
    outbound: Outbound, world: World
) -> None:
    assert outbound.addresses, "the recorder saw no login connection: it would see nothing"
    outbound.addresses.clear()
    answers = every_read(world)
    assert outbound.addresses == []
    assert {r.status_code for r in answers} == {200, 401, 403}


def test_k05_nothing_in_the_schema_can_hold_a_read_state(world: World) -> None:
    names = [
        f"{table}.{column}"
        for table, column in world.crm.pg.rows(
            "SELECT table_name, column_name FROM information_schema.columns "
            "WHERE table_schema = 'public' ORDER BY 1, 2"
        )
    ]
    assert any(name.startswith("action.") for name in names), "no action table: vacuous"
    assert [n for n in names if any(word in n.lower() for word in READ_STATE_WORDS)] == []


def test_k05_no_description_in_a_log_line_error_header_or_url(
    world: World, caplog: pytest.LogCaptureFixture
) -> None:
    every_logger_at_debug(caplog)
    answers = every_read(world)
    assert backend_records(caplog.records), "no backend record: the capture would be vacuous"
    assert ll.leaks(logged_text(caplog.records), *TEXT_MARKERS) == []
    for response in answers:
        headers = str(response.headers.multi_items())
        for marker in TEXT_MARKERS:
            assert marker not in headers
            assert marker not in str(response.request.url.path)
            if response.status_code >= 400:
                assert marker not in response.text, response.status_code
    # The answer carrying it is never stored by the browser (ADR-0005-C12).
    assert answers[0].headers["cache-control"] == "no-store"
    # Contrast: the marker is the description of A1, in A's own successful answer.
    entries = answers[0].json()["items"]
    assert [e["description"] for e in entries if e["id"] == world.a1] == [TEXT_MARKER]
