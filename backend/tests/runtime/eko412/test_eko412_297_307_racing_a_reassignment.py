"""#297 and #307: a write that a reassignment of the customer meets half-way is answered as what it
stored. A reassignment commits between the cancel of an ended visit, which it does not move, and the
cancel's read-back: the owner still gets the cancelled visit. A note edit holds its customer, so the
reassignment waits for it; the other way round the edit waits and is refused, nothing stored.

Runtime, on real PostgreSQL 18 and the OIDC stub; every value is synthetic.
"""

from datetime import datetime, timedelta

import pytest

from tests.runtime.eko301.conftest import MANAGER, REP_A, REP_AND_MANAGER, REP_B, Crm
from tests.runtime.eko307.conftest import (
    NOT_FOUND,
    NOT_PERMITTED,
    NOW,
    owners,
    plant_customer,
    plant_visit,
    reassign,
    status_and_json,
)
from tests.runtime.eko401.conftest import read_visit
from tests.runtime.eko402.conftest import cancel
from tests.runtime.eko403.conftest import edit_note, plant_note, raw_note_row, stored_note
from tests.runtime.eko411.conftest import HOLD_VISIT, interleaved, visits_of
from tests.runtime.eko412.conftest import sent_after
from tests.runtime.eko504.conftest import decide_cancel

pytestmark = pytest.mark.runtime

NAME = "Gospodarstwo 412"
TEXT = "Notatka 412 zmieniona"


class Scene:
    """Rep A's customer with an ended visit, a visit still to come and a note of A's."""

    def __init__(self, crm: Crm) -> None:
        self.crm = crm
        self.rep = crm.login(REP_A, ["rep"])
        crm.login(REP_B, ["rep"])
        self.manager = crm.login(MANAGER, ["manager"])
        self.customer = plant_customer(crm.pg, REP_A, NAME)
        self.ended = self.visit(NOW - timedelta(hours=3))
        self.later = self.visit(NOW + timedelta(days=2))
        self.note = plant_note(crm.pg, REP_A, self.customer, "Notatka 412")
        self.visit_note = plant_note(
            crm.pg, REP_A, self.customer, "Notatka 412 z wizyty", visit_id=self.ended
        )

    def await_decision(self, visit_id: str) -> None:
        """The state the poll leaves a visit in whose event was deleted in Google."""
        assert self.crm.pg.rows(
            "UPDATE visit SET awaiting_decision = true WHERE id = %s RETURNING id", (visit_id,)
        )

    def visit(self, starts: datetime) -> str:
        return plant_visit(self.crm.pg, REP_A, self.customer, starts, starts + timedelta(hours=1))


@pytest.fixture
def scene(crm: Crm) -> Scene:
    return Scene(crm)


def test_297_a_cancel_met_by_a_reassignment_answers_the_cancelled_visit(scene: Scene) -> None:
    move = [scene.customer]
    with sent_after(
        scene.crm, "UPDATE visit SET ", lambda: reassign(scene.manager, move, REP_B)
    ) as hook:
        answered = cancel(scene.rep, scene.ended)
    assert hook.result().status_code == 204
    # Contrast to the note edit below: a cancel holds no customer lock, so nothing waited.
    assert hook.waited is False
    assert owners(scene.crm.pg, "customer") == {scene.customer: REP_B}
    assert dict(visits_of(scene.crm.pg, scene.customer))[scene.ended] is True
    assert answered.status_code == 200, answered.text[:300]
    assert (answered.json()["id"], answered.json()["state"]) == (scene.ended, "cancelled")
    # The customer is another rep's by now: shown as an ordinary read shows it, by identifier only.
    assert NAME not in answered.text
    assert answered.json()["customer"] == read_visit(scene.rep, scene.ended).json()["customer"]
    assert answered.json()["customer"]["id"] == scene.customer


def test_297_contrast_a_cancel_nothing_meets_shows_the_customer(scene: Scene) -> None:
    answered = cancel(scene.rep, scene.ended)
    assert answered.status_code == 200, answered.text[:300]
    assert answered.json()["customer"]["name"] == NAME


def test_297_contrast_a_manager_is_shown_another_reps_customer(scene: Scene) -> None:
    both = scene.crm.login(REP_AND_MANAGER, ["rep", "manager"])
    starts = NOW - timedelta(hours=6)
    own = plant_visit(
        scene.crm.pg, REP_AND_MANAGER, scene.customer, starts, starts + timedelta(hours=1)
    )
    answered = cancel(both, own)
    assert answered.status_code == 200, answered.text[:300]
    assert answered.json()["state"] == "cancelled"
    # `manager` reads every customer, so the read-back hides nothing.
    assert answered.json()["customer"]["name"] == NAME


def test_297_contrast_a_cancel_after_the_reassignment_is_refused(scene: Scene) -> None:
    assert reassign(scene.manager, [scene.customer], REP_B).status_code == 204
    answered = cancel(scene.rep, scene.ended)
    assert status_and_json(answered) == NOT_PERMITTED
    assert dict(visits_of(scene.crm.pg, scene.customer))[scene.ended] is False


def test_297_a_cancel_decision_met_by_a_reassignment_hides_the_customer(scene: Scene) -> None:
    scene.await_decision(scene.ended)
    move = [scene.customer]
    with sent_after(
        scene.crm, "UPDATE visit SET ", lambda: reassign(scene.manager, move, REP_B)
    ) as hook:
        answered = decide_cancel(scene.rep, scene.ended)
    assert hook.result().status_code == 204
    assert hook.waited is False
    assert owners(scene.crm.pg, "customer") == {scene.customer: REP_B}
    assert dict(visits_of(scene.crm.pg, scene.customer))[scene.ended] is True
    assert answered.status_code == 200, answered.text[:300]
    assert (answered.json()["id"], answered.json()["state"]) == (scene.ended, "cancelled")
    assert NAME not in answered.text
    assert answered.json()["customer"] == read_visit(scene.rep, scene.ended).json()["customer"]
    assert answered.json()["customer"]["id"] == scene.customer


def test_297_contrast_a_cancel_decision_nothing_meets_shows_the_customer(scene: Scene) -> None:
    scene.await_decision(scene.ended)
    answered = decide_cancel(scene.rep, scene.ended)
    assert answered.status_code == 200, answered.text[:300]
    assert answered.json()["customer"]["name"] == NAME


def test_297_contrast_a_manager_deciding_is_shown_another_reps_customer(scene: Scene) -> None:
    both = scene.crm.login(REP_AND_MANAGER, ["rep", "manager"])
    starts = NOW - timedelta(hours=6)
    own = plant_visit(
        scene.crm.pg, REP_AND_MANAGER, scene.customer, starts, starts + timedelta(hours=1)
    )
    scene.await_decision(own)
    answered = decide_cancel(both, own)
    assert answered.status_code == 200, answered.text[:300]
    assert answered.json()["customer"]["name"] == NAME


def test_307_a_reassignment_waits_for_a_note_edit_in_flight(scene: Scene) -> None:
    move = [scene.customer]
    with sent_after(
        scene.crm, "UPDATE note SET ", lambda: reassign(scene.manager, move, REP_B)
    ) as hook:
        answered = edit_note(scene.rep, scene.note, {"text": TEXT})
    assert hook.result().status_code == 204
    assert answered.status_code == 200, answered.text[:300]
    assert answered.json()["text"] == TEXT
    assert hook.waited is True
    assert stored_note(scene.crm.pg, scene.note)["text"] == TEXT
    assert owners(scene.crm.pg, "customer") == {scene.customer: REP_B}


@pytest.mark.parametrize(
    ("on_visit", "refusal"),
    [
        pytest.param(False, NOT_FOUND, id="customer-note"),
        # Still readable by its author on the author's own visit, so refused, not missing (C53).
        pytest.param(True, NOT_PERMITTED, id="own-visit-note"),
    ],
)
def test_307_a_note_edit_waits_for_a_reassignment_in_flight_and_is_refused(
    scene: Scene, on_visit: bool, refusal: tuple[int, dict[str, str]]
) -> None:
    note = scene.visit_note if on_visit else scene.note
    before = raw_note_row(scene.crm.pg, note)
    moved, edited, waited = interleaved(
        scene.crm.pg,
        HOLD_VISIT,
        (scene.later,),
        lambda: reassign(scene.manager, [scene.customer], REP_B),
        lambda: edit_note(scene.rep, note, {"text": TEXT}),
    )
    assert moved.status_code == 204, moved.text[:300]
    assert status_and_json(edited) == refusal
    assert waited is True
    assert raw_note_row(scene.crm.pg, note) == before


def test_307_contrast_a_note_edit_on_another_customer_does_not_wait(scene: Scene) -> None:
    other = plant_customer(scene.crm.pg, REP_A, "Gospodarstwo 412 drugie")
    note = plant_note(scene.crm.pg, REP_A, other, "Notatka 412 druga")
    moved, edited, waited = interleaved(
        scene.crm.pg,
        HOLD_VISIT,
        (scene.later,),
        lambda: reassign(scene.manager, [scene.customer], REP_B),
        lambda: edit_note(scene.rep, note, {"text": TEXT}),
    )
    assert moved.status_code == 204, moved.text[:300]
    assert edited.status_code == 200, edited.text[:300]
    assert waited is False
