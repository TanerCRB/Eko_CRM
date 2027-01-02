"""EKO-3-07 K-03, as EKO-5-06 restates it (ADR-0006 *Reassignment (CUS-10)*, ADR-0006-C27
replaced; ADR-0005 *What may appear in logs*, ADR-0002-C13): for each moved visit, and only for a
moved visit, the deletion of the previous owner's event and a create for the new owner are queued
at the reassignment's instant, and no transfer mark is written. Nothing leaves the system in the
request: no outbound connection, no row but the owners, event records and jobs, no customer text
and no previous owner in a log line, error body or URL.

The injected clock is fixed to an instant other than the wall clock, so a job stamped from the
database's or the host's time is seen. Runtime, on real PostgreSQL and the OIDC stub; every value
is synthetic.
"""

import logging
import unicodedata
from datetime import UTC, datetime

import pytest
from psycopg import sql

from tests.runtime.eko201.conftest import Browser, FakeClock
from tests.runtime.eko301.conftest import MANAGER, REP_A, REP_B, Crm
from tests.runtime.eko303.test_eko303_k06_no_nip_in_any_log import every_logger_at_debug
from tests.runtime.eko304.test_eko304_k06_literal_input_no_echo import (
    backend_records,
    logged_text,
)
from tests.runtime.eko307.conftest import (
    NOW,
    NOWHERE,
    REP_C,
    REP_D,
    marks,
    moved,
    owners,
    plant_holdings,
    plant_record,
    queued,
    reassign,
    reassign_raw,
    removals,
    snapshot,
)
from tests.runtime.eko401.test_eko401_k07_writes_only_the_visit_no_call_no_value_in_logs import (
    Outbound,
    application_tables,
    outbound,
)
from tests.support import log_lines as ll
from tests.support.pg_instance import Postgres

pytestmark = pytest.mark.runtime

__all__ = ["outbound"]

TOKEN = "k03r307"
NAME_MARKER = f"Gospodarstwo-{TOKEN}-Źdźbło"
ADDRESS_MARKER = f"ul. Tajna-{TOKEN} 7"
CONTACT_MARKER = "+48601307307"
NOTE_MARKER = f"Notatka-{TOKEN}-zażółć"
ACTION_MARKER = f"Akcja-{TOKEN}-gęślą"
OWNER_COLUMNS = {"customer", "visit", "action"}


class Scene:
    """Rep A's X (carrying the markers) and Y, rep B's V; A, B, C, D and the manager logged in."""

    def __init__(self, crm: Crm, clock: FakeClock) -> None:
        assert clock.at == NOW
        self.crm = crm
        self.rep_a: Browser = crm.login(REP_A, ["rep"])
        self.rep_b: Browser = crm.login(REP_B, ["rep"])
        crm.login(REP_C, ["rep"])
        crm.login(REP_D, ["rep"])
        self.manager: Browser = crm.login(MANAGER, ["manager"])
        pg = crm.pg
        self.x = plant_holdings(pg, REP_A, NAME_MARKER, NOW)
        self.y = plant_holdings(pg, REP_A, "Gospodarstwo Igrek", NOW)
        self.v = plant_holdings(pg, REP_B, "Gospodarstwo Wu", NOW)
        pg.rows(
            "UPDATE customer SET street = %s WHERE id = %s RETURNING id",
            (ADDRESS_MARKER, self.x.customer),
        )
        pg.rows(
            "UPDATE customer_contact SET value = %s WHERE customer_id = %s RETURNING id",
            (CONTACT_MARKER, self.x.customer),
        )
        pg.rows("UPDATE note SET text = %s WHERE customer_id = %s RETURNING id",
                (NOTE_MARKER, self.x.customer))  # fmt: skip
        pg.rows("UPDATE action SET description = %s WHERE customer_id = %s RETURNING id",
                (ACTION_MARKER, self.x.customer))  # fmt: skip


@pytest.fixture
def scene(crm: Crm, clock: FakeClock) -> Scene:
    return Scene(crm, clock)


def test_k03_each_moved_visits_event_leaves_its_previous_owner_for_the_new_one(
    scene: Scene,
) -> None:
    assert NOW.date() != datetime.now(UTC).date(), "the instant must differ from the wall clock"
    visit_owners = owners(scene.crm.pg, "visit")
    for visit_id, owner in visit_owners.items():
        plant_record(scene.crm.pg, visit_id, owner)
    moved(reassign(scene.manager, [scene.x.customer, scene.y.customer, scene.v.customer], REP_B))
    expected = {
        visit_id: visit_owners[visit_id] for held in (scene.x, scene.y) for visit_id in held.future
    }
    assert removals(scene.crm.pg) == expected
    assert queued(scene.crm.pg) == {visit_id: (REP_B, NOW) for visit_id in expected}
    assert marks(scene.crm.pg) == {}
    assert expected[scene.x.visits["by_c"]] == REP_C
    after = owners(scene.crm.pg, "visit")
    assert {after[visit_id] for visit_id in expected} == {REP_B}


def test_k03_contrast_nothing_queued_for_a_visit_that_did_not_move(scene: Scene) -> None:
    for visit_id, owner in owners(scene.crm.pg, "visit").items():
        plant_record(scene.crm.pg, visit_id, owner)
    moved(reassign(scene.manager, [scene.x.customer, scene.v.customer], REP_B))
    marked = set(queued(scene.crm.pg))
    assert set(removals(scene.crm.pg)) == marked
    assert marked == scene.x.future
    unmoved = scene.x.past | scene.y.future | scene.y.past | scene.v.future | scene.v.past
    assert not marked & unmoved


def test_k03_the_transfer_storage_holds_no_customer_value_and_never_cascades(
    scene: Scene,
) -> None:
    columns = scene.crm.pg.rows(
        "SELECT column_name::text FROM information_schema.columns "
        "WHERE table_schema = 'public' AND table_name = 'visit_calendar_transfer' ORDER BY 1"
    )
    assert columns == [("from_owner_subject",), ("reassigned_at",), ("visit_id",)]
    actions = scene.crm.pg.rows(
        "SELECT confrelid::regclass::text, confdeltype, confupdtype FROM pg_constraint "
        "WHERE conrelid = 'visit_calendar_transfer'::regclass AND contype = 'f'"
    )
    assert actions == [("visit", "a", "a")]


@pytest.mark.parametrize("second", [REP_C, REP_A], ids=["a-b-c", "a-b-a"])
def test_k03_a_second_reassignment_queues_for_the_last_owner_alone(
    scene: Scene, second: str
) -> None:
    moved(reassign(scene.manager, [scene.x.customer], REP_B))
    assert queued(scene.crm.pg) == {visit_id: (REP_B, NOW) for visit_id in scene.x.future}
    # Ten minutes later: the second instant shows; "ends_after" has ended by then and stays B's.
    later = datetime(2026, 11, 12, 8, 10, tzinfo=UTC)
    scene.crm.app.state.clock = FakeClock(later)
    moved(reassign(scene.manager, [scene.x.customer], second))
    ended = scene.x.visits["ends_after"]
    assert queued(scene.crm.pg) == {
        visit_id: (REP_B, NOW) if visit_id == ended else (second, later)
        for visit_id in scene.x.future
    }
    # B's creates were never sent, so nothing is due for removal.
    assert removals(scene.crm.pg) == {}
    after = owners(scene.crm.pg, "visit")
    still_future = scene.x.future - {scene.x.visits["ends_after"]}
    assert {after[visit_id] for visit_id in still_future} == {second}


def test_k03_an_archived_customers_surviving_future_visit_is_queued(scene: Scene) -> None:
    archived = plant_holdings(
        scene.crm.pg,
        REP_A,
        "Gospodarstwo Archiwalne",
        NOW,
        archived_at=datetime(2026, 11, 1, tzinfo=UTC),
    )
    moved(reassign(scene.manager, [archived.customer], REP_B))
    assert set(queued(scene.crm.pg)) == archived.future


def test_k03_no_outbound_connection_is_opened(outbound: Outbound, scene: Scene) -> None:
    assert outbound.addresses, "the recorder saw no login connection: it would see nothing"
    outbound.addresses.clear()
    moved(reassign(scene.manager, [scene.x.customer, scene.y.customer], REP_B))
    reassign(scene.manager, [scene.x.customer], MANAGER)
    reassign(scene.manager, [NOWHERE], REP_B)
    assert outbound.addresses == []


def every_row_but_owners_and_calendar_work(pg: Postgres) -> dict[str, list[str]]:
    """Every row of every application table, the owner column of customers, visits and actions
    left out and the event records and jobs skipped."""
    rows = {}
    with pg.connect() as connection:
        for table in application_tables(pg):
            if table in ("calendar_event", "background_job"):
                continue
            row = "to_jsonb(t) - 'owner_subject'" if table in OWNER_COLUMNS else "to_jsonb(t)"
            query = sql.SQL("SELECT ({})::text FROM {} t ORDER BY 1").format(
                sql.SQL(row), sql.Identifier(table)
            )
            rows[table] = [found for (found,) in connection.execute(query).fetchall()]
    return rows


def test_k03_no_row_is_added_but_the_event_records_and_their_jobs(scene: Scene) -> None:
    before = every_row_but_owners_and_calendar_work(scene.crm.pg)
    assert "app_session" in before and before["visit"]
    assert before["visit_calendar_transfer"] == []
    moved(reassign(scene.manager, [scene.x.customer, scene.y.customer], REP_B))
    assert every_row_but_owners_and_calendar_work(scene.crm.pg) == before
    assert len(queued(scene.crm.pg)) == len(scene.x.future) + len(scene.y.future)


def test_k03_no_customer_text_or_previous_owner_in_a_log_line_error_body_or_url(
    scene: Scene, caplog: pytest.LogCaptureFixture
) -> None:
    markers = tuple(
        form
        for marker in (NAME_MARKER, ADDRESS_MARKER, CONTACT_MARKER, NOTE_MARKER, ACTION_MARKER)
        for form in sorted({unicodedata.normalize(f, marker) for f in ("NFC", "NFD")})
    )
    every_logger_at_debug(caplog)
    answers = [
        reassign(scene.manager, [scene.x.customer, scene.y.customer], REP_B),
        reassign(scene.manager, [scene.x.customer], REP_C),
        reassign(scene.manager, [scene.x.customer], MANAGER),
        reassign(scene.manager, [scene.x.customer, NOWHERE], REP_D),
        reassign(scene.manager, [scene.x.customer], NAME_MARKER),
        reassign_raw(scene.manager, {"customer_ids": [NAME_MARKER], "target": REP_D}),
        reassign_raw(scene.manager, {"customer_ids": [scene.x.customer], "uwaga": NOTE_MARKER}),
        reassign(scene.rep_a, [scene.x.customer], NAME_MARKER),
    ]
    assert answers[0].status_code == 204 and answers[1].status_code == 204
    assert all(r.status_code >= 400 for r in answers[2:]), [r.status_code for r in answers]
    assert backend_records(caplog.records), "no backend record: the capture would be vacuous"
    text = logged_text(caplog.records)
    assert ll.leaks(text, *markers) == []
    assert REP_A not in text
    for response in answers:
        assert all(m not in str(response.headers.multi_items()) for m in markers)
        assert all(m not in str(response.request.url) for m in markers)
        assert all(m not in response.text for m in markers), response.status_code
        assert REP_A not in response.text
    # Contrast: the scan finds a marker the test itself writes into the captured log.
    logging.getLogger("app.eko307_probe").info("probe %s", NAME_MARKER)
    assert ll.leaks(logged_text(caplog.records), *markers) == [NAME_MARKER]


def test_k03_reassigning_to_the_current_owner_queues_nothing(scene: Scene) -> None:
    before = snapshot(scene.crm.pg)
    moved(reassign(scene.manager, [scene.v.customer], REP_B))
    assert snapshot(scene.crm.pg) == before
    assert queued(scene.crm.pg) == {}
