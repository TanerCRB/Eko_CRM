"""EKO-4-02 K-05 (ACC-8, PRH-4; ADR-0005 PD-C2, PD-C4 and *What may appear in logs*; Out of scope
EKO-5): a change writes nothing but the named visit's row, makes no outbound call, and puts no
customer or visit value in a log.

One scenario runs every change operation, successful and refused: edits, reschedules, cancels and
repeat cancels, a Held and a cancelled visit's refusals, an archived customer's, another rep's,
the manager-only and the `rep`+`manager` callers', and each body refusal. Around it: every customer
and contact row, every other visit (a twin of the same owner, customer, start and end included),
every application table other than `visit`, the outbound-connection recorder of EKO-4-01 K-07 and
every in-process logger at DEBUG. Runtime, on real PostgreSQL and the OIDC stub; every value is
synthetic.
"""

import unicodedata
from datetime import UTC, datetime
from typing import Any

import pytest

from tests.runtime.eko201.conftest import FakeClock
from tests.runtime.eko301.conftest import MANAGER, REP_A, REP_AND_MANAGER, REP_B, Crm
from tests.runtime.eko303.test_eko303_k06_no_nip_in_any_log import every_logger_at_debug
from tests.runtime.eko304.test_eko304_k06_literal_input_no_echo import (
    backend_records,
    logged_text,
)
from tests.runtime.eko305.conftest import edit as edit_customer
from tests.runtime.eko305.conftest import read_json, snapshot
from tests.runtime.eko401.conftest import (
    customer,
    planned_id,
    raw_visit_row,
    visit_body,
    visit_rows,
)
from tests.runtime.eko401.test_eko401_k07_writes_only_the_visit_no_call_no_value_in_logs import (
    Outbound,
    every_row_but_visits,
    every_row_but_visits_and_their_jobs,
    outbound,
    rows_not_a_visits_own,
)
from tests.runtime.eko402.conftest import DAY, cancel, change_body, edit, reschedule, times_body
from tests.runtime.eko406.conftest import plant_archived
from tests.support import log_lines as ll

pytestmark = pytest.mark.runtime

__all__ = ["outbound"]

TOKEN = "k05e402"
ADDRESS_MARKER = f"Zagrodowa-{TOKEN}-ąę <b>"
NAME_MARKER = f"Łąka-{TOKEN}"
PHONE_MARKER = "+48601040205"
EMAIL_MARKER = f"{TOKEN}@visit.example"
MARKERS = tuple(
    form
    for marker in (ADDRESS_MARKER, NAME_MARKER, PHONE_MARKER, EMAIL_MARKER)
    for form in {unicodedata.normalize("NFC", marker), unicodedata.normalize("NFD", marker)}
)
NEW = ((DAY, "12:00"), (DAY, "13:00"))


class Scene:
    """Rep A's visits on a customer carrying every marker: the named one, its twin, a Held one, a
    cancelled one, and one on an archived customer; rep B's own visit; every session made before
    anything is measured."""

    def __init__(self, crm: Crm) -> None:
        self.crm = crm
        crm.app.state.clock = FakeClock(datetime(2026, 11, 30, 7, 30, tzinfo=UTC))
        self.rep_a, self.rep_b = crm.login(REP_A, ["rep"]), crm.login(REP_B, ["rep"])
        self.manager = crm.login(MANAGER, ["manager"])
        self.both = crm.login(REP_AND_MANAGER, ["rep", "manager"])
        self.marked = customer(
            self.rep_a,
            NAME_MARKER,
            street="ul. Polna 1",
            contacts=[
                {"kind": "phone", "value": PHONE_MARKER, "primary": True},
                {"kind": "email", "value": EMAIL_MARKER},
            ],
        )
        body = visit_body(self.marked, own_address=ADDRESS_MARKER)
        self.named, self.twin = planned_id(self.rep_a, body), planned_id(self.rep_a, body)
        self.held = planned_id(
            self.rep_a,
            visit_body(self.marked, (DAY, "07:00"), (DAY, "08:00"), own_address=ADDRESS_MARKER),
        )
        self.cancelled = planned_id(self.rep_a, body)
        assert cancel(self.rep_a, self.cancelled).status_code == 200
        archived = customer(self.rep_a, "Gospodarstwo Archiwalne 402")
        self.on_archived = planned_id(self.rep_a, visit_body(archived))
        # Archived past the application, so the visit stays Planned and its refusals are the
        # archived customer's: since EKO-4-06 the archive would cancel it (A-3 A).
        plant_archived(crm.pg, archived, datetime(2026, 11, 30, 7, 30, tzinfo=UTC))
        assert read_json(self.rep_a, archived)["archived"] is True
        self.of_b = planned_id(self.rep_b, visit_body(customer(self.rep_b, "Gospodarstwo B 402")))

    def others(self) -> dict[str, str]:
        """Every visit row but the named one, as text."""
        return {
            row[0]: raw_visit_row(self.crm.pg, row[0])
            for row in visit_rows(self.crm.pg)
            if row[0] != self.named
        }


def every_change(scene: Scene) -> list[Any]:
    """Every change operation of the task once on the named visit or a refused one; the answers
    in order."""
    a, named = scene.rep_a, scene.named
    marked = change_body(*NEW, own_address=ADDRESS_MARKER)
    return [
        edit(a, named, marked),
        edit(a, named, change_body((DAY, "12:00"), (DAY, "14:00"), own_address=ADDRESS_MARKER)),
        reschedule(a, named, times_body((DAY, "15:00"), (DAY, "16:00"))),
        edit(a, scene.held, marked),
        reschedule(a, scene.held, times_body(*NEW)),
        edit(a, scene.cancelled, marked),
        reschedule(a, scene.cancelled, times_body(*NEW)),
        cancel(a, scene.cancelled),
        edit(a, scene.on_archived, marked),
        reschedule(a, scene.on_archived, times_body(*NEW)),
        edit(scene.rep_b, named, marked),
        reschedule(scene.rep_b, named, times_body(*NEW)),
        cancel(scene.rep_b, named),
        edit(a, scene.of_b, marked),
        cancel(a, scene.of_b),
        edit(scene.manager, named, marked),
        cancel(scene.manager, named),
        edit(scene.both, scene.of_b, marked),
        cancel(scene.both, scene.of_b),
        edit(a, named, change_body((DAY, "13:00"), (DAY, "12:00"), own_address=ADDRESS_MARKER)),
        edit(
            a,
            named,
            change_body(
                ("2026-10-25", "02:30"), ("2026-10-25", "04:00"), own_address=ADDRESS_MARKER
            ),
        ),
        edit(a, named, change_body(*NEW, own_address=ADDRESS_MARKER + "x" * 300)),
        edit(a, named, change_body(*NEW, own_address=ADDRESS_MARKER, customer_id=scene.marked)),
        edit(a, named, change_body(*NEW, own_address=ADDRESS_MARKER, owner_subject=REP_B)),
        a.send("DELETE", f"/api/visits/{named}"),
        cancel(a, named),
        cancel(a, named),
    ]


def test_k05_changes_write_only_the_named_visit(crm: Crm) -> None:
    scene = Scene(crm)
    customers_before, tables_before = snapshot(crm), every_row_but_visits_and_their_jobs(crm.pg)
    jobs_before = rows_not_a_visits_own(crm.pg)
    others_before, named_before = scene.others(), raw_visit_row(crm.pg, scene.named)
    assert scene.twin in others_before and "app_session" in tables_before
    answers = every_change(scene)
    assert [r.status_code for r in answers[:3]] == [200, 200, 200]
    assert snapshot(crm) == customers_before
    # D-5 on #329: every table but the visit's own event record, job and flag stays byte-equal.
    assert every_row_but_visits_and_their_jobs(crm.pg) == tables_before
    assert rows_not_a_visits_own(crm.pg) == jobs_before
    assert scene.others() == others_before
    # Contrast: the named visit's row does change.
    assert raw_visit_row(crm.pg, scene.named) != named_before


def test_k05_contrast_a_customer_edit_with_the_marker_street_changes_the_customer(
    crm: Crm,
) -> None:
    scene = Scene(crm)
    before = snapshot(crm)
    changed = edit_customer(
        scene.rep_a, scene.marked, {"name": NAME_MARKER, "street": ADDRESS_MARKER}
    )
    assert changed.status_code == 200, changed.text
    assert snapshot(crm) != before


def test_k05_no_outbound_connection_is_opened_by_a_change(crm: Crm, outbound: Outbound) -> None:
    scene = Scene(crm)
    assert outbound.addresses, "the recorder saw no login connection: it would see nothing"
    outbound.addresses.clear()
    every_change(scene)
    assert outbound.addresses == []


def test_k05_no_customer_or_visit_value_reaches_a_log_line(
    crm: Crm, caplog: pytest.LogCaptureFixture
) -> None:
    scene = Scene(crm)
    every_logger_at_debug(caplog)
    answers = every_change(scene)
    assert backend_records(caplog.records), "no backend record: the capture would be vacuous"
    assert ll.leaks(logged_text(caplog.records), *MARKERS) == []
    # Contrast: the marker is in the move answer itself, so the capture would see a leak.
    assert answers[0].json()["own_address"] == ADDRESS_MARKER


def test_k05_edge_markup_and_diacritics_in_the_own_address_are_stored_and_answered_as_text(
    crm: Crm,
) -> None:
    scene = Scene(crm)
    shown = edit(scene.rep_a, scene.named, change_body(*NEW, own_address=ADDRESS_MARKER))
    assert shown.status_code == 200, shown.text
    assert shown.json()["own_address"] == ADDRESS_MARKER
    assert ADDRESS_MARKER in raw_visit_row(crm.pg, scene.named)


def test_k05_no_unsynchronised_or_outbox_fact_exists(crm: Crm) -> None:
    scene = Scene(crm)
    tables = set(every_row_but_visits(crm.pg)) | {"visit"}
    every_change(scene)
    assert set(every_row_but_visits(crm.pg)) | {"visit"} == tables
    columns = {
        name
        for (name,) in crm.pg.rows(
            "SELECT column_name FROM information_schema.columns "
            "WHERE table_schema = 'public' AND table_name = 'visit'"
        )
    }
    assert not {c for c in columns if "sync" in c or "outbox" in c or "job" in c}
