"""EKO-4-04 K-07, first half (ACC-8, PRH-4, PRH-5; ADR-0005 PD-C3, *What may appear in logs*, the
EKO-4-04 addendum's ADR-0005-C26; the Story's "no call to Google, no calendar event, no reminder,
e-mail or notification"): an action write changes nothing outside its own action and history,
opens no outbound connection, and puts its description and the staff names in no log line, error
body, header or URL.

One scenario runs every create, edit and status change, successful and refused. The snapshot is
taken before any action exists on the note or the customer, so a side effect of the first action
is caught. Around it: every customer, contact, visit and note row, every other action and its
history (a twin with the same description from the same note included), every other application
table, the outbound-connection recorder of EKO-4-01 K-07 and every in-process logger at DEBUG.
Runtime, on real PostgreSQL and the OIDC stub; every value is synthetic.
"""

import unicodedata
from datetime import UTC, datetime
from typing import Any

import httpx
import pytest
from psycopg import sql

from tests.runtime.eko201.conftest import Browser, FakeClock
from tests.runtime.eko301.conftest import ADMINISTRATOR, MANAGER, REP_A, REP_B, Crm
from tests.runtime.eko303.test_eko303_k06_no_nip_in_any_log import every_logger_at_debug
from tests.runtime.eko304.test_eko304_k06_literal_input_no_echo import (
    backend_records,
    logged_text,
)
from tests.runtime.eko401.conftest import customer
from tests.runtime.eko401.test_eko401_k07_writes_only_the_visit_no_call_no_value_in_logs import (
    Outbound,
    application_tables,
    outbound,
)
from tests.runtime.eko403.conftest import set_display_name
from tests.runtime.eko404.conftest import (
    DONE,
    IN_PROGRESS,
    NOWHERE,
    TO_DO,
    action_rows,
    body,
    change,
    change_rows,
    change_with,
    create,
    created_id,
    edit,
    history,
    own_note,
    raw_action,
    read,
)
from tests.support import log_lines as ll
from tests.support.pg_instance import Postgres

pytestmark = pytest.mark.runtime

__all__ = ["outbound"]

TOKEN = "k07a404"
TEXT_MARKER = f"Oddzwonić-{TOKEN}-zażółć <i>tajne</i>"
NAME_MARKER = f"Źdźbło-{TOKEN}-Ąnna"
MARKERS = tuple(
    form
    for marker in (TEXT_MARKER, NAME_MARKER)
    for form in sorted({unicodedata.normalize("NFC", marker), unicodedata.normalize("NFD", marker)})
)
ACTION_TABLES = ("action", "action_status_change")


def every_row_but_actions(pg: Postgres) -> dict[str, list[str]]:
    """Every row of every application table but the action tables: customers, contacts, visits
    and notes, the source note included, and every session and copy."""
    rows = {}
    with pg.connect() as connection:
        for table in application_tables(pg):
            if table in ACTION_TABLES:
                continue
            query = sql.SQL("SELECT to_jsonb(t)::text FROM {} t ORDER BY 1").format(
                sql.Identifier(table)
            )
            rows[table] = [row[0] for row in connection.execute(query).fetchall()]
    return rows


class Scene:
    """Rep A's customer with two notes: the source note has no action yet when measured; the other
    holds the twin (same description) with a history row. Rep B's own customer; the manager; every
    session made before anything is measured."""

    def __init__(self, crm: Crm) -> None:
        self.crm = crm
        crm.app.state.clock = FakeClock(datetime(2026, 12, 1, 8, 0, tzinfo=UTC))
        self.rep_a: Browser = crm.login(REP_A, ["rep"])
        self.rep_b = crm.login(REP_B, ["rep"])
        self.manager = crm.login(MANAGER, ["manager"])
        self.admin = crm.login(ADMINISTRATOR, ["administrator"])
        set_display_name(crm.pg, REP_A, unicodedata.normalize("NFC", NAME_MARKER))
        self.customer_a = customer(self.rep_a, "Gospodarstwo K07 404")
        self.source = own_note(self.rep_a, self.customer_a, "Źródło K07")
        self.other_note = own_note(self.rep_a, self.customer_a, "Inna K07")
        self.twin = created_id(create(self.rep_a, body(self.other_note, TEXT_MARKER)))
        assert change(self.rep_a, self.twin, IN_PROGRESS).status_code == 200
        self.customer_b = customer(self.rep_b, "Gospodarstwo K07 404 B")
        self.note_b = own_note(self.rep_b, self.customer_b)


@pytest.fixture
def scene(crm: Crm) -> Scene:
    return Scene(crm)


def every_write(scene: Scene) -> list[httpx.Response]:
    """Every action write of the task once, successful and refused; the answers in order. The
    first four succeed: the first action on the source note, its edit, two status changes."""
    a, marked = scene.rep_a, body(scene.source, TEXT_MARKER, due_date="2026-12-10")
    first = create(a, marked)
    action_id = first.json()["id"] if first.status_code == 201 else NOWHERE
    return [
        first,
        edit(a, action_id, {"description": TEXT_MARKER + " poprawione", "due_date": None}),
        change(a, action_id, IN_PROGRESS),
        change(scene.manager, action_id, DONE),
        # K-01 refusals.
        create(scene.rep_b, marked),
        create(scene.manager, marked),
        create(scene.admin, marked),
        create(a, {**marked, "note_id": NOWHERE}),
        create(a, {**marked, "owner_subject": REP_B}),
        create(a, {**marked, "note_id": "nie-uuid"}),
        # K-02 refusals, each carrying the marker where a value is sent.
        create(a, {**marked, "description": TEXT_MARKER + "x" * 1_000}),
        create(a, {**marked, "description": TEXT_MARKER + "\u0000"}),
        create(a, {**marked, "due_date": TEXT_MARKER}),
        edit(a, action_id, {"description": TEXT_MARKER * 400}),
        edit(a, action_id, {"description": "　", "due_date": TEXT_MARKER}),
        create(a, {**marked, "opis": TEXT_MARKER}),
        # K-03 and K-04 refusals.
        change(a, action_id, IN_PROGRESS),
        change(a, action_id, TEXT_MARKER),
        change_with(a, action_id, {"status": TO_DO, "note": TEXT_MARKER}),
        change(scene.rep_b, action_id, TO_DO),
        change(scene.manager, action_id, TO_DO),
        edit(scene.manager, action_id, {"description": TEXT_MARKER}),
        edit(scene.rep_b, action_id, {"description": TEXT_MARKER}),
        change(scene.admin, action_id, TO_DO),
    ]


def test_k07_an_action_write_changes_no_other_record(scene: Scene) -> None:
    tables_before = every_row_but_actions(scene.crm.pg)
    assert scene.source in "".join(tables_before["note"]) and "app_session" in tables_before
    actions_before, changes_before = action_rows(scene.crm.pg), change_rows(scene.crm.pg)
    twin_before = raw_action(scene.crm.pg, scene.twin)
    answers = every_write(scene)
    assert [r.status_code for r in answers[:4]] == [201, 200, 200, 200]
    assert all(r.status_code >= 400 for r in answers[4:]), [r.status_code for r in answers]
    assert every_row_but_actions(scene.crm.pg) == tables_before
    written = answers[0].json()["id"]
    assert [r for r in action_rows(scene.crm.pg) if written not in r] == actions_before
    assert raw_action(scene.crm.pg, scene.twin) == twin_before
    assert change_rows(scene.crm.pg, scene.twin) == changes_before
    # Contrast: the written action and its history do change.
    assert len(change_rows(scene.crm.pg, written)) == 2


def test_k07_no_outbound_connection_is_opened_by_an_action_write(
    outbound: Outbound, scene: Scene
) -> None:
    assert outbound.addresses, "the recorder saw no login connection: it would see nothing"
    outbound.addresses.clear()
    every_write(scene)
    assert outbound.addresses == []


def test_k07_no_description_or_name_in_a_log_line_error_header_or_url(
    scene: Scene, caplog: pytest.LogCaptureFixture
) -> None:
    every_logger_at_debug(caplog)
    answers = every_write(scene)
    action_id = answers[0].json()["id"]
    reads = [read(scene.rep_a, action_id), history(scene.rep_a, action_id)]
    assert backend_records(caplog.records), "no backend record: the capture would be vacuous"
    assert ll.leaks(logged_text(caplog.records), *MARKERS) == []
    for response in [*answers, *reads]:
        headers = str(response.headers.multi_items())
        url = str(response.request.url)
        for marker in MARKERS:
            assert marker not in headers
            assert marker not in url
            if response.status_code >= 400:
                assert marker not in response.text, response.status_code
    # Contrast: both markers are in the action's own successful answers, so they were in the flow.
    shown: dict[str, Any] = answers[0].json()
    assert shown["description"] == TEXT_MARKER
    assert shown["owner_name"] == shown["author_name"] == NAME_MARKER
    assert reads[1].json()["items"][0]["changer_name"] == NAME_MARKER
