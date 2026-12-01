"""EKO-4-03 K-05 (VIS-12, NOT-1; gate 1 G-4 A; ADR-0003-C45 and the ADR-0005 addendum: no cascading
action on either link of a note): cancelling a visit, or marking a Held one "did not happen",
leaves its notes stored, linked to the visit and the customer, readable and editable by their
authors; a reschedule and a repeat cancel do too. The schema read at head shows neither of the
note's links with a cascading action, and the customer link not nullable. Runtime, on real
PostgreSQL and the OIDC stub; every value is synthetic.
"""

from datetime import UTC, datetime

import psycopg
import pytest

from tests.runtime.eko201.conftest import Browser, FakeClock
from tests.runtime.eko301.conftest import MANAGER, REP_A, Crm
from tests.runtime.eko401.conftest import customer, planned_id, read_visit, visit_body
from tests.runtime.eko402.conftest import DAY, cancel, ok, reschedule, times_body
from tests.runtime.eko403.conftest import (
    add_to_customer,
    add_to_visit,
    added_id,
    customer_notes,
    edit_note,
    listed_ids,
    raw_note_row,
    visit_notes,
)
from tests.support.pg_instance import Postgres

pytestmark = pytest.mark.runtime

BEFORE = datetime(2026, 11, 30, 8, 0, tzinfo=UTC)
# 10:00 to 11:00 Warsaw on DAY ends at 10:00Z; this is after it.
AFTER = datetime(2026, 11, 30, 12, 0, tzinfo=UTC)
LATER_DAY = "2026-12-04"


class Scene:
    def __init__(self, crm: Crm) -> None:
        self.crm = crm
        self.clock = FakeClock(BEFORE)
        crm.app.state.clock = self.clock
        self.rep_a: Browser = crm.login(REP_A, ["rep"])
        self.manager = crm.login(MANAGER, ["manager"])
        self.customer_a = customer(self.rep_a, "Gospodarstwo K05")
        self.planned = planned_id(
            self.rep_a, visit_body(self.customer_a, (LATER_DAY, "10:00"), (LATER_DAY, "11:00"))
        )
        self.held = planned_id(
            self.rep_a, visit_body(self.customer_a, (DAY, "10:00"), (DAY, "11:00"))
        )
        self.planned_notes = [
            added_id(add_to_visit(self.rep_a, self.planned, {"text": f"Odwołana {n}"}))
            for n in range(2)
        ]
        self.held_notes = [
            added_id(add_to_visit(self.rep_a, self.held, {"text": "Nie odbyła się"}))
        ]
        self.manager_note = added_id(
            add_to_customer(self.manager, self.customer_a, {"text": "Kierownik K05"})
        )
        self.clock.at = AFTER
        assert ok(read_visit(self.rep_a, self.held))["state"] == "held"

    def rows(self) -> dict[str, str]:
        every = [*self.planned_notes, *self.held_notes, self.manager_note]
        return {n: raw_note_row(self.crm.pg, n) for n in every}


@pytest.fixture
def scene(crm: Crm) -> Scene:
    return Scene(crm)


def test_k05_cancel_and_did_not_happen_leave_the_notes_as_they_were(scene: Scene) -> None:
    before = scene.rows()
    assert ok(cancel(scene.rep_a, scene.planned))["state"] == "cancelled"
    assert ok(cancel(scene.rep_a, scene.held))["state"] == "cancelled"
    # Contrast: the visits did change.
    for visit_id in (scene.planned, scene.held):
        assert ok(read_visit(scene.rep_a, visit_id))["state"] == "cancelled"
    assert scene.rows() == before
    assert sorted(listed_ids(visit_notes(scene.rep_a, scene.planned))) == sorted(
        scene.planned_notes
    )
    assert listed_ids(visit_notes(scene.rep_a, scene.held)) == scene.held_notes
    under_customer = listed_ids(customer_notes(scene.rep_a, scene.customer_a))
    assert set(under_customer) == set(before)
    for note_id in (*scene.planned_notes, *scene.held_notes):
        assert ok(edit_note(scene.rep_a, note_id, {"text": "Po odwołaniu"}))["text"] == (
            "Po odwołaniu"
        )
    assert raw_note_row(scene.crm.pg, scene.manager_note) == before[scene.manager_note]


def test_k05_edge_a_repeat_cancel_and_a_reschedule_leave_the_notes_as_they_were(
    scene: Scene,
) -> None:
    before = scene.rows()
    ok(
        reschedule(
            scene.rep_a, scene.planned, times_body(("2026-12-05", "09:00"), ("2026-12-05", "10:00"))
        )
    )
    assert scene.rows() == before
    ok(cancel(scene.rep_a, scene.planned))
    ok(cancel(scene.rep_a, scene.planned))
    assert scene.rows() == before


def test_k05_edge_a_note_added_after_the_cancel_sits_alongside_the_earlier_ones(
    scene: Scene,
) -> None:
    ok(cancel(scene.rep_a, scene.planned))
    later = added_id(add_to_visit(scene.rep_a, scene.planned, {"text": "Po fakcie"}))
    assert sorted(listed_ids(visit_notes(scene.rep_a, scene.planned))) == sorted(
        [*scene.planned_notes, later]
    )


def note_links(pg: Postgres) -> dict[str, tuple[str, str, str]]:
    """Each foreign key of the note table: its column, the table it refers to, and its delete
    and update actions as `pg_constraint` holds them (`a` is no action)."""
    rows = pg.rows(
        "SELECT a.attname, c.confrelid::regclass::text, c.confdeltype, c.confupdtype "
        "FROM pg_constraint c JOIN pg_attribute a "
        "ON a.attrelid = c.conrelid AND a.attnum = ANY (c.conkey) "
        "WHERE c.conrelid = 'note'::regclass AND c.contype = 'f'"
    )
    return {
        str(column): (str(target), str(on_delete), str(on_update))
        for column, target, on_delete, on_update in rows
    }


def test_k05_edge_no_link_of_a_note_has_a_cascading_action(scene: Scene) -> None:
    assert note_links(scene.crm.pg) == {
        "customer_id": ("customer", "a", "a"),
        "visit_id": ("visit", "a", "a"),
    }
    nullable = dict(
        scene.crm.pg.rows(
            "SELECT column_name, is_nullable FROM information_schema.columns "
            "WHERE table_schema = 'public' AND table_name = 'note'"
        )
    )
    assert (nullable["customer_id"], nullable["visit_id"]) == ("NO", "YES")
    # Contrast: deleting a visit that still has notes is refused by the schema, not cascaded.
    with pytest.raises(psycopg.errors.ForeignKeyViolation):
        scene.crm.pg.rows("DELETE FROM visit WHERE id = %s RETURNING id", (scene.planned,))
    assert sorted(listed_ids(visit_notes(scene.rep_a, scene.planned))) == sorted(
        scene.planned_notes
    )
