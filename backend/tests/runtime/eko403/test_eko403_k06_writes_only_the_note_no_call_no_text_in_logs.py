"""EKO-4-03 K-06, first half (ACC-8, PRH-5; ADR-0005 PD-C3, ADR-0005-C25 and *What may appear in
logs*; the Story's "no call to Google, no calendar event, no e-mail or notification"): writing a
note changes no other record, makes no outbound call, and puts its text and its author's name in
no log line, error body, header or URL.

One scenario runs every create and edit, successful and refused: each refusal of K-01, K-03 and
K-04. Around it: every customer and contact row, every visit, every other note, every application
table other than the note table, the outbound-connection recorder of EKO-4-01 K-07 and every
in-process logger at DEBUG. Runtime, on real PostgreSQL and the OIDC stub; every value is
synthetic.
"""

import unicodedata
from datetime import UTC, datetime
from typing import Any

import httpx
import pytest
from psycopg import sql

from tests.runtime.eko201.conftest import Browser, FakeClock
from tests.runtime.eko301.conftest import (
    ADMINISTRATOR,
    MANAGER,
    REP_A,
    REP_AND_MANAGER,
    REP_B,
    Crm,
)
from tests.runtime.eko303.test_eko303_k06_no_nip_in_any_log import every_logger_at_debug
from tests.runtime.eko304.test_eko304_k06_literal_input_no_echo import (
    backend_records,
    logged_text,
)
from tests.runtime.eko305.conftest import snapshot
from tests.runtime.eko401.conftest import customer, planned_id, visit_body, visit_rows
from tests.runtime.eko401.test_eko401_k07_writes_only_the_visit_no_call_no_value_in_logs import (
    Outbound,
    application_tables,
    outbound,
)
from tests.runtime.eko403.conftest import (
    NOWHERE,
    add_to_customer,
    add_to_visit,
    added_id,
    edit_note,
    note_rows,
    raw_note_row,
    set_display_name,
)
from tests.support import log_lines as ll
from tests.support.pg_instance import Postgres

pytestmark = pytest.mark.runtime

__all__ = ["outbound"]

TOKEN = "k06n403"
TEXT_MARKER = f"Rozmowa-{TOKEN}-zażółć <i>tajne</i>"
NAME_MARKER = f"Źdźbło-{TOKEN}-Ąnna"
MARKERS = tuple(
    form
    for marker in (TEXT_MARKER, NAME_MARKER)
    for form in sorted({unicodedata.normalize("NFC", marker), unicodedata.normalize("NFD", marker)})
)
DAY = "2026-12-03"


def every_row_but_notes_and_visits(pg: Postgres) -> dict[str, list[str]]:
    rows = {}
    with pg.connect() as connection:
        for table in application_tables(pg):
            if table in ("note", "visit"):
                continue
            query = sql.SQL("SELECT to_jsonb(t)::text FROM {} t ORDER BY 1").format(
                sql.Identifier(table)
            )
            rows[table] = [row[0] for row in connection.execute(query).fetchall()]
    return rows


class Scene:
    """Rep A's customer and visit; the named note, its twin (same author, text and visit) and a
    manager note; rep B's own customer; every session made before anything is measured."""

    def __init__(self, crm: Crm) -> None:
        self.crm = crm
        crm.app.state.clock = FakeClock(datetime(2026, 11, 20, 8, 0, tzinfo=UTC))
        self.rep_a: Browser = crm.login(REP_A, ["rep"])
        self.rep_b = crm.login(REP_B, ["rep"])
        self.manager = crm.login(MANAGER, ["manager"])
        self.both = crm.login(REP_AND_MANAGER, ["rep", "manager"])
        self.admin = crm.login(ADMINISTRATOR, ["administrator"])
        set_display_name(crm.pg, REP_A, unicodedata.normalize("NFC", NAME_MARKER))
        self.customer_a = customer(self.rep_a, "Gospodarstwo K06")
        self.visit_a = planned_id(
            self.rep_a, visit_body(self.customer_a, (DAY, "10:00"), (DAY, "11:00"))
        )
        self.customer_b = customer(self.rep_b, "Gospodarstwo K06 B")
        self.named = added_id(add_to_visit(self.rep_a, self.visit_a, {"text": TEXT_MARKER}))
        self.twin = added_id(add_to_visit(self.rep_a, self.visit_a, {"text": TEXT_MARKER}))
        self.manager_note = added_id(
            add_to_customer(self.manager, self.customer_a, {"text": "Kierownik K06"})
        )

    def others(self) -> list[str]:
        return [r for r in note_rows(self.crm.pg) if self.named not in r]


@pytest.fixture
def scene(crm: Crm) -> Scene:
    return Scene(crm)


def every_write(scene: Scene) -> list[httpx.Response]:
    """Every create and edit of the task once, successful and refused; the answers in order. The
    first three succeed: a create on the visit, a create on the customer, the named note's edit."""
    a, marked = scene.rep_a, {"text": TEXT_MARKER}
    return [
        add_to_visit(a, scene.visit_a, marked),
        add_to_customer(a, scene.customer_a, marked),
        edit_note(a, scene.named, {"text": TEXT_MARKER + " poprawione"}),
        # K-01 refusals.
        add_to_visit(scene.rep_b, scene.visit_a, marked),
        add_to_customer(scene.rep_b, scene.customer_a, marked),
        add_to_visit(scene.manager, scene.visit_a, marked),
        add_to_visit(scene.both, scene.visit_a, marked),
        add_to_visit(scene.admin, scene.visit_a, marked),
        add_to_customer(scene.admin, scene.customer_a, marked),
        add_to_visit(a, NOWHERE, marked),
        add_to_visit(a, scene.visit_a, {**marked, "author_subject": REP_B}),
        add_to_customer(a, scene.customer_a, {**marked, "by_manager": True}),
        a.send("POST", "/api/visits/nie-uuid/notes", json=marked),
        # K-03 refusals.
        edit_note(scene.manager, scene.named, marked),
        edit_note(scene.both, scene.named, marked),
        edit_note(a, scene.manager_note, marked),
        edit_note(scene.rep_b, scene.named, marked),
        edit_note(a, scene.named, {**marked, "visit_id": NOWHERE}),
        # K-04 refusals, each carrying the marker where a value is sent.
        add_to_visit(a, scene.visit_a, {"text": TEXT_MARKER + "x" * 10_000}),
        add_to_visit(a, scene.visit_a, {"text": TEXT_MARKER + "\u0000"}),
        add_to_customer(a, scene.customer_a, {"text": " 　 "}),
        add_to_customer(a, scene.customer_a, {"text": None}),
        edit_note(a, scene.named, {"text": TEXT_MARKER + "x" * 10_000}),
        edit_note(a, scene.named, {"text": "\t"}),
        add_to_visit(a, scene.visit_a, {"text": TEXT_MARKER * 4_000}),
        add_to_customer(a, scene.customer_a, {"tekst": TEXT_MARKER}),
    ]


def test_k06_a_note_write_changes_no_other_record(scene: Scene) -> None:
    customers_before = snapshot(scene.crm)
    visits_before, tables_before = (
        visit_rows(scene.crm.pg),
        every_row_but_notes_and_visits(scene.crm.pg),
    )
    others_before, named_before = scene.others(), raw_note_row(scene.crm.pg, scene.named)
    assert scene.twin in "".join(others_before) and "app_session" in tables_before
    count_before = len(note_rows(scene.crm.pg))
    answers = every_write(scene)
    assert [r.status_code for r in answers[:3]] == [201, 201, 200]
    assert all(r.status_code >= 400 for r in answers[3:]), [r.status_code for r in answers]
    assert snapshot(scene.crm) == customers_before
    assert visit_rows(scene.crm.pg) == visits_before
    assert every_row_but_notes_and_visits(scene.crm.pg) == tables_before
    # Every note but the named one and the two the successful creates added is as it was.
    created = {answers[0].json()["id"], answers[1].json()["id"]}
    assert [r for r in scene.others() if not any(c in r for c in created)] == others_before
    assert len(note_rows(scene.crm.pg)) == count_before + 2
    # Contrast: the named note does change.
    assert raw_note_row(scene.crm.pg, scene.named) != named_before


def test_k06_edge_an_edit_leaves_its_twin_byte_equal(scene: Scene) -> None:
    twin = raw_note_row(scene.crm.pg, scene.twin)
    assert edit_note(scene.rep_a, scene.named, {"text": "Inna treść"}).status_code == 200
    assert raw_note_row(scene.crm.pg, scene.twin) == twin


def test_k06_no_outbound_connection_is_opened_by_a_note_write(
    outbound: Outbound, scene: Scene
) -> None:
    assert outbound.addresses, "the recorder saw no login connection: it would see nothing"
    outbound.addresses.clear()
    every_write(scene)
    assert outbound.addresses == []


def test_k06_no_note_text_or_author_name_in_a_log_line_error_header_or_url(
    scene: Scene, caplog: pytest.LogCaptureFixture
) -> None:
    every_logger_at_debug(caplog)
    answers = every_write(scene)
    assert backend_records(caplog.records), "no backend record: the capture would be vacuous"
    assert ll.leaks(logged_text(caplog.records), *MARKERS) == []
    for response in answers:
        headers = str(response.headers.multi_items())
        url = str(response.request.url)
        for marker in MARKERS:
            assert marker not in headers
            assert marker not in url
            if response.status_code >= 400:
                assert marker not in response.text, response.status_code
    # Contrast: both markers are in the note's own successful answers, so they were in the flow.
    shown: dict[str, Any] = answers[0].json()
    assert shown["text"] == TEXT_MARKER
    assert shown["author_name"] == NAME_MARKER
