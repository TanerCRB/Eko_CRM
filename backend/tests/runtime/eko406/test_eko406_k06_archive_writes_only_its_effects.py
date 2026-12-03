"""EKO-4-06 K-06 (CUS-9; the Story's "What must stay as it is"; ADR-0005 PD-C2, *What may appear in
logs* and C24; ADR-0006 identifiers; Out of scope EKO-5-02): archiving deletes nothing, rewrites no
note, sends nothing out, queues nothing, puts no visit, note or action text in any log record,
answer body, header or `Location`, and reuses no identifier.

One scenario runs the K-01..K-05 sequence: an archive refused by an injected database error and
retried, a repeat by the rep and by the manager, another rep's and an administrator's refusals, a
restore, an action created on the archived customer's note and an archive after the restore, and a
manager's archive of a second customer. Visit addresses, note texts and action descriptions carry
unique markers with Polish diacritics, in NFC and NFD. Around it: every logger captured at DEBUG
(the engine's included), the outbound-connection recorder of EKO-4-01 K-07, the row counts of every
owned table after each step, every note row, every identifier issued, every application table and
column. Runtime, on real PostgreSQL and the OIDC stub; every value is synthetic.
"""

import logging
import re
import socket
import unicodedata
from datetime import UTC, datetime, timedelta

import httpx
import pytest

from tests.runtime.eko201.conftest import Browser, FakeClock
from tests.runtime.eko301.conftest import ADMINISTRATOR, MANAGER, REP_A, REP_B, Crm
from tests.runtime.eko305.conftest import archive, restore
from tests.runtime.eko312.conftest import capture_every_logger, engine_records, leaks
from tests.runtime.eko401.conftest import customer
from tests.runtime.eko401.test_eko401_k07_writes_only_the_visit_no_call_no_value_in_logs import (
    Outbound,
    every_row_but_visits,
    outbound,
)
from tests.runtime.eko404.conftest import IN_PROGRESS, body, change, create, created_id, ok
from tests.runtime.eko404.conftest import own_note as note_on
from tests.runtime.eko406.conftest import OWNED_TABLES, owned_rows, plant_visit
from tests.runtime.eko406.test_eko406_k04_archive_is_one_outcome import (
    HISTORY_INSERT,
    FaultOn,
    starts,
)
from tests.support.pg_instance import Postgres

pytestmark = pytest.mark.runtime

__all__ = ["outbound"]

NOW = datetime(2026, 12, 10, 9, 0, tzinfo=UTC)
HOUR = timedelta(hours=1)
TOKEN = "k06e406"
ADDRESS_MARKER = f"Żółć-406-{TOKEN}-adres <b>pole</b>"
NOTE_MARKER = f"Żółć-406-{TOKEN}-notatka <script>x</script>"
ACTION_MARKER = f"Żółć-406-{TOKEN}-akcja ąę"
MARKERS = tuple(
    form
    for marker in (ADDRESS_MARKER, NOTE_MARKER, ACTION_MARKER)
    for form in sorted({unicodedata.normalize("NFC", marker), unicodedata.normalize("NFD", marker)})
)


def application_columns(pg: Postgres) -> list[tuple[str, str]]:
    return [
        (table, column)
        for table, column in pg.rows(
            "SELECT table_name, column_name FROM information_schema.columns "
            "WHERE table_schema = 'public' ORDER BY table_name, column_name"
        )
    ]


class Scene:
    """Rep A's customers X and Y, each with a future visit, a Held visit, a note and a To do and
    an In progress action carrying the markers; rep B, the manager and an administrator; every
    session made before anything is measured."""

    def __init__(self, crm: Crm) -> None:
        self.crm = crm
        self.clock = FakeClock(NOW)
        crm.app.state.clock = self.clock
        self.rep_a: Browser = crm.login(REP_A, ["rep"])
        self.rep_b: Browser = crm.login(REP_B, ["rep"])
        self.manager: Browser = crm.login(MANAGER, ["manager"])
        self.admin: Browser = crm.login(ADMINISTRATOR, ["administrator"])
        self.x, self.x_note = self.customer_with_records("Gospodarstwo K06 X")
        self.y, _ = self.customer_with_records("Gospodarstwo K06 Y")

    def customer_with_records(self, name: str) -> tuple[str, str]:
        pg = self.crm.pg
        customer_id = customer(self.rep_a, name)
        address = unicodedata.normalize("NFC", ADDRESS_MARKER)
        plant_visit(pg, REP_A, customer_id, NOW + HOUR, NOW + 2 * HOUR, own_address=address)
        plant_visit(pg, REP_A, customer_id, NOW - 2 * HOUR, NOW - HOUR, own_address=address)
        note = note_on(self.rep_a, customer_id, NOTE_MARKER)
        created_id(create(self.rep_a, body(note, ACTION_MARKER)))
        open_one = created_id(create(self.rep_a, body(note, ACTION_MARKER + " w toku")))
        ok(change(self.rep_a, open_one, IN_PROGRESS))
        return customer_id, note


class Watch:
    """What the sequence is measured by after each step."""

    def __init__(self, pg: Postgres) -> None:
        self.pg = pg
        first = owned_rows(pg)
        self.counts = [{t: len(first[t]) for t in OWNED_TABLES}]
        self.notes = first["note"]
        self.issued = {t: set(first[t]) for t in ("visit", "action_status_change")}
        self.tables = application_columns(pg)

    def step(self) -> None:
        rows = owned_rows(self.pg)
        self.counts.append({t: len(rows[t]) for t in OWNED_TABLES})
        assert rows["note"] == self.notes
        for table, seen in self.issued.items():
            assert seen <= set(rows[table]), table
            seen |= set(rows[table])


def run_sequence(scene: Scene, watch: Watch) -> list[httpx.Response]:
    """The K-01..K-05 sequence, measured after each step; the answers of the archive path."""
    crm, a, x = scene.crm, scene.rep_a, scene.x
    answers: list[httpx.Response] = []

    def send(response: httpx.Response) -> httpx.Response:
        answers.append(response)
        watch.step()
        return response

    fault = FaultOn(
        crm.app.state.database.engine,
        starts(HISTORY_INSERT),
        re.compile(r"\baction_status_change\b"),
        "eko406_fault",
    )
    try:
        assert send(archive(a, x)).status_code == 503
    finally:
        fault.remove()
    assert fault.fired == 1
    assert send(archive(a, x)).status_code == 200
    assert send(archive(a, x)).status_code == 200
    assert send(archive(scene.manager, x)).status_code == 200
    assert send(archive(scene.rep_b, x)).status_code == 404
    assert send(archive(scene.admin, x)).status_code == 403
    assert send(restore(a, x)).status_code == 200
    created_id(create(a, body(scene.x_note, ACTION_MARKER + " po archiwizacji")))
    scene.clock.at = NOW + HOUR
    assert send(archive(a, x)).status_code == 200
    assert send(archive(scene.manager, scene.y)).status_code == 200
    return answers


@pytest.fixture
def scene(crm: Crm) -> Scene:
    return Scene(crm)


def test_k06_the_sequence_deletes_nothing_rewrites_no_note_and_reuses_no_identifier(
    scene: Scene,
) -> None:
    watch = Watch(scene.crm.pg)
    run_sequence(scene, watch)
    for before, after in zip(watch.counts, watch.counts[1:], strict=False):
        assert all(after[t] >= before[t] for t in OWNED_TABLES), (before, after)
    # Contrast: the sequence did write history rows, so the counts were not measured idle.
    assert watch.counts[-1]["action_status_change"] > watch.counts[0]["action_status_change"]
    assert application_columns(scene.crm.pg) == watch.tables


def test_k06_no_row_of_any_table_other_than_the_owned_ones_is_written(scene: Scene) -> None:
    """No queue, job, reminder or notification row: every other application table as before."""
    before = {t: r for t, r in every_row_but_visits(scene.crm.pg).items() if t not in OWNED_TABLES}
    run_sequence(scene, Watch(scene.crm.pg))
    after = {t: r for t, r in every_row_but_visits(scene.crm.pg).items() if t not in OWNED_TABLES}
    assert "app_session" in after
    assert after == before


def test_k06_no_marker_reaches_a_log_record_or_an_archive_answer(
    scene: Scene, caplog: pytest.LogCaptureFixture
) -> None:
    capture_every_logger(caplog)
    answers = run_sequence(scene, Watch(scene.crm.pg))
    assert engine_records(caplog.records), "no engine record: the capture would be vacuous"
    assert leaks(caplog.records, MARKERS) == []
    for answered in answers:
        carried = answered.text + repr(answered.headers.multi_items())
        assert not [m for m in MARKERS if m in carried], answered.status_code
        assert all(m not in str(answered.url) for m in MARKERS)


def test_k06_contrast_a_planted_log_line_with_the_marker_is_caught(
    scene: Scene, caplog: pytest.LogCaptureFixture
) -> None:
    capture_every_logger(caplog)
    logging.getLogger("app.data.visits").warning("planted %s", ADDRESS_MARKER)
    assert leaks(caplog.records, MARKERS) != []


def test_k06_no_outbound_connection_is_opened_by_the_sequence(
    outbound: Outbound, scene: Scene
) -> None:
    assert outbound.addresses, "the recorder saw no login connection: it would see nothing"
    outbound.addresses.clear()
    run_sequence(scene, Watch(scene.crm.pg))
    assert outbound.addresses == []


def test_k06_contrast_a_planted_outbound_connection_is_recorded(outbound: Outbound) -> None:
    outbound.addresses.clear()
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
        probe.connect_ex(("127.0.0.1", 9))
    assert outbound.addresses == [("127.0.0.1", 9)]
