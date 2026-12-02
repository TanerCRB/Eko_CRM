"""EKO-4-04 QA contrasts (K-03, K-04, K-07; gate 1 G-6 A, G-8 A, Q-A A, Q-C A): the cases the
developer's suite left to a single mechanism or to none.

- K-01, create under the note scope: a note rep A wrote on rep B's customer (planted, as a later
  reassignment leaves one) is the only note whose authorship condition holds for rep A while the
  note scope does not, so only it shows that the inserting statement carries the scope.
- K-04, edit under the action scope: the planted action (owner and author rep A, on rep B's
  customer) is the only row on which the edit's owner-and-author condition holds while the scope
  does not, so only it shows that the edit's `UPDATE` carries the scope (G-6 A, Q-A A).
- Q-C A, permission before the transition: a change both refused to the caller and outside the
  glossary is 403, never 409; the owner making the same change gets the 409.
- K-03, recording order: many changes at one instant are listed in the order they were recorded,
  never in an order an instant or an identifier could give.
- K-07, a write later than its note: the developer's K-07 scene never moves the clock, so a source
  note whose timestamp an action write sets to "now" reads byte-equal; here the clock moves first.
- K-03 and K-07, the schema as migrated: a status outside the glossary, a second change at one
  position, and a delete of a note or an action an action or a change refers to are refused
  by PostgreSQL itself, so the database holds no such row whatever the application does.

Runtime, on real PostgreSQL and the OIDC stub; every value is synthetic.
"""

import uuid
from datetime import UTC, datetime, timedelta

import psycopg
import pytest

from tests.runtime.eko201.conftest import Browser, FakeClock
from tests.runtime.eko301.conftest import MANAGER, REP_A, REP_B, Crm
from tests.runtime.eko401.conftest import NOT_PERMITTED, answer, customer, status_and_json
from tests.runtime.eko403.conftest import plant_note
from tests.runtime.eko404.conftest import (
    CANCELLED,
    DONE,
    IN_PROGRESS,
    NOWHERE,
    TO_DO,
    TRANSITION_REFUSED,
    action_rows,
    body,
    change,
    change_rows,
    create,
    created,
    created_id,
    edit,
    history,
    items,
    of_note,
    ok,
    own_note,
    plant_action,
    raw_action,
    set_status,
    stored,
)
from tests.runtime.eko404.test_eko404_k07_writes_only_its_action_no_call_no_text_in_logs import (
    every_row_but_actions,
)
from tests.support.pg_instance import Postgres

pytestmark = pytest.mark.runtime

NOW = datetime(2026, 12, 1, 8, 0, tzinfo=UTC)
EDIT = {"description": "Opis QA", "due_date": "2026-12-21"}


class Scene:
    """Rep A's customer, note and own action; rep B's customer and note; the planted action
    (owner and author rep A, on rep B's customer); and the manager."""

    def __init__(self, crm: Crm) -> None:
        self.crm = crm
        self.clock = FakeClock(NOW)
        crm.app.state.clock = self.clock
        self.rep_a: Browser = crm.login(REP_A, ["rep"])
        self.rep_b = crm.login(REP_B, ["rep"])
        self.manager = crm.login(MANAGER, ["manager"])
        self.customer_a = customer(self.rep_a, "Gospodarstwo QA 404 A")
        self.note_a = own_note(self.rep_a, self.customer_a)
        self.action_a = created_id(create(self.rep_a, body(self.note_a, "Własna QA")))
        self.customer_b = customer(self.rep_b, "Gospodarstwo QA 404 B")
        self.note_b = own_note(self.rep_b, self.customer_b)
        self.planted = plant_action(crm.pg, self.note_b, REP_A, REP_A, description="Posadzona QA")

    def frozen(self, action_id: str) -> tuple[str, list[str]]:
        return raw_action(self.crm.pg, action_id), change_rows(self.crm.pg, action_id)


@pytest.fixture
def scene(crm: Crm) -> Scene:
    return Scene(crm)


def test_qa_k01_rep_a_naming_its_own_planted_note_on_rep_b_customer_is_answered_as_nowhere(
    scene: Scene,
) -> None:
    planted_note = plant_note(scene.crm.pg, REP_A, scene.customer_b, "Notatka posadzona QA")
    before = action_rows(scene.crm.pg)
    refused = create(scene.rep_a, body(planted_note, "Z posadzonej"))
    assert refused.status_code == 404
    assert answer(refused) == answer(create(scene.rep_a, body(NOWHERE, "Z posadzonej")))
    assert action_rows(scene.crm.pg) == before


def test_qa_k01_contrast_rep_a_creates_from_the_note_it_wrote_on_its_own_customer(
    scene: Scene,
) -> None:
    # One element changes against the planted case: the note's customer is rep A's own.
    own = plant_note(scene.crm.pg, REP_A, scene.customer_a, "Notatka własna QA")
    shown = created(create(scene.rep_a, body(own, "Z własnej")))
    assert (shown["note_id"], shown["customer_id"]) == (own, scene.customer_a)


def test_qa_k04_rep_a_editing_its_own_planted_action_on_rep_b_customer_is_answered_as_nowhere(
    scene: Scene,
) -> None:
    before = scene.frozen(scene.planted)
    assert answer(edit(scene.rep_a, scene.planted, EDIT)) == answer(
        edit(scene.rep_a, NOWHERE, EDIT)
    )
    assert edit(scene.rep_a, NOWHERE, EDIT).status_code == 404
    assert scene.frozen(scene.planted) == before
    # Its history and its note's list are out of rep A's reach as well.
    assert answer(history(scene.rep_a, scene.planted)) == answer(history(scene.rep_a, NOWHERE))
    assert answer(of_note(scene.rep_a, scene.note_b)) == answer(of_note(scene.rep_a, NOWHERE))


def test_qa_k04_contrast_rep_a_edits_the_action_it_owns_and_wrote_on_its_own_customer(
    scene: Scene,
) -> None:
    # One element changes against the planted case: the action's customer is rep A's own.
    shown = ok(edit(scene.rep_a, scene.action_a, EDIT))
    assert (shown["description"], shown["due_date"]) == (EDIT["description"], EDIT["due_date"])
    assert stored(scene.crm.pg, scene.action_a)["description"] == EDIT["description"]


def test_qa_q_c_a_change_refused_to_the_caller_and_by_the_glossary_is_403_not_409(
    scene: Scene,
) -> None:
    set_status(scene.crm.pg, scene.action_a, DONE)
    before = scene.frozen(scene.action_a)
    # The manager may not move a rep's action to In progress, and Done -> In progress is no
    # transition: permission is judged first (Q-C A).
    assert status_and_json(change(scene.manager, scene.action_a, IN_PROGRESS)) == NOT_PERMITTED
    # Rep B reads the planted action and does not own it: the same order.
    set_status(scene.crm.pg, scene.planted, CANCELLED)
    assert status_and_json(change(scene.rep_b, scene.planted, IN_PROGRESS)) == NOT_PERMITTED
    assert scene.frozen(scene.action_a) == before


def test_qa_q_c_contrast_the_owner_making_the_same_change_gets_the_transition_refusal(
    scene: Scene,
) -> None:
    set_status(scene.crm.pg, scene.action_a, DONE)
    before = scene.frozen(scene.action_a)
    # One element changes: the caller is the owner.
    assert status_and_json(change(scene.rep_a, scene.action_a, IN_PROGRESS)) == TRANSITION_REFUSED
    assert scene.frozen(scene.action_a) == before


def test_qa_k03_many_changes_at_one_instant_are_listed_in_recording_order(scene: Scene) -> None:
    steps = [
        (TO_DO, IN_PROGRESS),
        (IN_PROGRESS, TO_DO),
        (TO_DO, DONE),
        (DONE, TO_DO),
        (TO_DO, CANCELLED),
        (CANCELLED, TO_DO),
        (TO_DO, IN_PROGRESS),
        (IN_PROGRESS, CANCELLED),
        (CANCELLED, TO_DO),
        (TO_DO, IN_PROGRESS),
        (IN_PROGRESS, DONE),
        (DONE, TO_DO),
    ]
    for _, target in steps:
        assert ok(change(scene.rep_a, scene.action_a, target))["status"] == target
    rows = items(history(scene.rep_a, scene.action_a))
    assert [(r["from_status"], r["to_status"]) for r in rows] == steps
    assert {datetime.fromisoformat(r["changed_at"]) for r in rows} == {NOW}


def _refused(pg: Postgres, statement: str, params: tuple[object, ...]) -> type[Exception]:
    with pytest.raises(psycopg.errors.IntegrityError) as refused:
        pg.rows(statement, params)
    return type(refused.value)


INSERT_CHANGE = (
    "INSERT INTO action_status_change (id, action_id, position, from_status, to_status, "
    "changer_subject, by_manager, changed_at) "
    "VALUES (%s, %s, %s, %s, %s, %s, false, '2026-12-01T08:00:00Z') RETURNING id"
)


def change_row(action_id: str, position: int, pair: tuple[str, str]) -> tuple[object, ...]:
    return (str(uuid.uuid4()), action_id, position, *pair, REP_A)


def test_qa_k03_the_database_refuses_a_status_outside_the_glossary(scene: Scene) -> None:
    pg = scene.crm.pg
    before = scene.frozen(scene.action_a)
    update = "UPDATE action SET status = %s WHERE id = %s RETURNING id"
    for value in ("archived", "Done", ""):
        assert _refused(pg, update, (value, scene.action_a)) is psycopg.errors.CheckViolation
    for pair in (("archived", TO_DO), (TO_DO, "archived")):
        refused = _refused(pg, INSERT_CHANGE, change_row(scene.action_a, 1, pair))
        assert refused is psycopg.errors.CheckViolation, pair
    assert scene.frozen(scene.action_a) == before


def test_qa_k03_contrast_the_database_takes_every_glossary_status(scene: Scene) -> None:
    pg = scene.crm.pg
    for value in (IN_PROGRESS, DONE, CANCELLED, TO_DO):
        set_status(pg, scene.action_a, value)
        assert stored(pg, scene.action_a)["status"] == value
    pg.rows(INSERT_CHANGE, change_row(scene.action_a, 1, (CANCELLED, TO_DO)))
    assert len(change_rows(pg, scene.action_a)) == 1


def test_qa_k03_the_database_refuses_a_second_change_at_one_position(scene: Scene) -> None:
    pg = scene.crm.pg
    pg.rows(INSERT_CHANGE, change_row(scene.action_a, 1, (TO_DO, IN_PROGRESS)))
    refused = _refused(pg, INSERT_CHANGE, change_row(scene.action_a, 1, (IN_PROGRESS, DONE)))
    assert refused is psycopg.errors.UniqueViolation
    # Contrast: the next position, and the same position on another action, are taken.
    pg.rows(INSERT_CHANGE, change_row(scene.action_a, 2, (IN_PROGRESS, DONE)))
    pg.rows(INSERT_CHANGE, change_row(scene.planted, 1, (TO_DO, DONE)))
    assert len(change_rows(pg, scene.action_a)) == 2


def test_qa_k07_a_note_or_action_that_an_action_or_change_refers_to_is_never_deleted_with_it(
    scene: Scene,
) -> None:
    pg = scene.crm.pg
    ok(change(scene.rep_a, scene.action_a, DONE))
    before = scene.frozen(scene.action_a)
    for statement, key in (
        ("DELETE FROM note WHERE id = %s RETURNING id", scene.note_a),
        ("DELETE FROM action WHERE id = %s RETURNING id", scene.action_a),
    ):
        refused = _refused(pg, statement, (key,))
        assert refused is psycopg.errors.ForeignKeyViolation, statement
    assert scene.frozen(scene.action_a) == before


def test_qa_k07_contrast_an_action_without_a_status_change_is_deleted_alone(scene: Scene) -> None:
    # One element changes against the refused action delete: no status change refers to it.
    pg = scene.crm.pg
    assert pg.rows("DELETE FROM action WHERE id = %s RETURNING id", (scene.planted,))
    assert pg.rows("SELECT id FROM note WHERE id = %s", (scene.note_b,))


def test_qa_k07_an_action_written_a_day_after_its_note_leaves_every_other_row_byte_equal(
    scene: Scene,
) -> None:
    source = own_note(scene.rep_a, scene.customer_a, "Źródło QA")
    scene.clock.at = NOW + timedelta(days=1)
    before = every_row_but_actions(scene.crm.pg)
    assert source in "".join(before["note"])
    action_id = created_id(create(scene.rep_a, body(source, "Pierwsza z tej notatki")))
    ok(edit(scene.rep_a, action_id, EDIT))
    ok(change(scene.rep_a, action_id, IN_PROGRESS))
    ok(change(scene.manager, action_id, DONE))
    assert every_row_but_actions(scene.crm.pg) == before


def test_qa_k07_contrast_the_action_written_a_day_later_carries_the_later_instant(
    scene: Scene,
) -> None:
    # The write did happen at the moved clock: its own row and history change, the note's not.
    source = own_note(scene.rep_a, scene.customer_a, "Źródło QA")
    scene.clock.at = NOW + timedelta(days=1)
    action_id = created_id(create(scene.rep_a, body(source, "Pierwsza z tej notatki")))
    ok(change(scene.rep_a, action_id, IN_PROGRESS))
    assert stored(scene.crm.pg, action_id)["created_at"] == NOW + timedelta(days=1)
    assert len(change_rows(scene.crm.pg, action_id)) == 1
