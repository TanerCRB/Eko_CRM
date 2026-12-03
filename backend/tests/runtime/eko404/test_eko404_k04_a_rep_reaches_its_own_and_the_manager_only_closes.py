"""EKO-4-04 K-04 (ACC-4, ACC-5, ACC-6, ACC-8, PRH-4, PRH-6; the EKO-4-04 addendum's ADR-0003-C47,
C48, C49; gate 1 G-2 A, G-3 A, G-4 A, G-6 A, G-9 A; Q-A, Q-B, Q-C A): a rep reaches only its own
customers' actions and changes only the actions it owns; the manager reads all, closes any, and
does nothing else to a rep's action.

The read scope of an action is its customer's owner, joined as for notes (G-6 A); the action's own
owner decides who changes it, never who sees it. Before reassignment the two coincide for every
action an operation can make, so an action owned by rep A is planted on rep B's customer: it is
listed to B and not to A, and it is the only row that tells the two predicates apart. Runtime, on
real PostgreSQL and the OIDC stub; every value is synthetic.
"""

from collections.abc import Callable
from datetime import UTC, datetime

import httpx
import pytest

from tests.runtime.eko201.conftest import Browser, FakeClock
from tests.runtime.eko301.conftest import (
    ADMINISTRATOR,
    MANAGER,
    REP_A,
    REP_AND_MANAGER,
    REP_B,
    ROLE_LESS,
    Crm,
)
from tests.runtime.eko401.conftest import NOT_PERMITTED, answer, customer, status_and_json
from tests.runtime.eko403.conftest import set_display_name
from tests.runtime.eko404.conftest import (
    CANCELLED,
    DONE,
    IN_PROGRESS,
    NOWHERE,
    TO_DO,
    action_rows,
    body,
    change,
    change_count,
    change_rows,
    create,
    created_id,
    edit,
    every_action,
    history,
    ids,
    items,
    of_customer,
    of_note,
    ok,
    own_note,
    plant_action,
    raw_action,
    read,
    set_status,
    stored,
)

pytestmark = pytest.mark.runtime

NOW = datetime(2026, 12, 1, 8, 0, tzinfo=UTC)
NAMES = {REP_A: "Anna Właścicielka", MANAGER: "Marek Zamykający", REP_AND_MANAGER: "Bożena Obie"}
EDIT = {"description": "Nowy opis", "due_date": "2026-12-20"}


class Scene:
    """Rep A's customer with its note, its own action and one the manager created for it; rep
    B's customer with its note and own action; the planted action (owner A on B's customer); the
    `rep`+`manager` caller's own customer and action; and the refused callers."""

    def __init__(self, crm: Crm) -> None:
        self.crm = crm
        crm.app.state.clock = FakeClock(NOW)
        self.rep_a: Browser = crm.login(REP_A, ["rep"])
        self.rep_b = crm.login(REP_B, ["rep"])
        self.manager = crm.login(MANAGER, ["manager"])
        self.both = crm.login(REP_AND_MANAGER, ["rep", "manager"])
        self.admin = crm.login(ADMINISTRATOR, ["administrator"])
        self.role_less = crm.login(ROLE_LESS, [])
        self.anonymous = crm.open_browser(crm.app)
        for subject, name in NAMES.items():
            set_display_name(crm.pg, subject, name)
        self.customer_a = customer(self.rep_a, "Gospodarstwo K04 404 A")
        self.note_a = own_note(self.rep_a, self.customer_a)
        self.action_a = created_id(create(self.rep_a, body(self.note_a, "Własna A")))
        self.manager_note = own_note(self.manager, self.customer_a, "Notatka kierownika")
        self.for_a = created_id(create(self.manager, body(self.manager_note, "Od kierownika")))
        self.customer_b = customer(self.rep_b, "Gospodarstwo K04 404 B")
        self.note_b = own_note(self.rep_b, self.customer_b)
        self.action_b = created_id(create(self.rep_b, body(self.note_b, "Własna B")))
        self.planted = plant_action(crm.pg, self.note_b, REP_A, REP_A, description="Posadzona")
        self.customer_both = customer(self.both, "Gospodarstwo K04 404 obie")
        self.note_both = own_note(self.both, self.customer_both)
        self.action_both = created_id(create(self.both, body(self.note_both, "Obie własna")))

    def fresh_a(self, status: str = TO_DO) -> str:
        action_id = created_id(create(self.rep_a, body(self.note_a, "Świeża A")))
        if status != TO_DO:
            set_status(self.crm.pg, action_id, status)
        return action_id

    def frozen(self, action_id: str) -> tuple[str, list[str]]:
        return raw_action(self.crm.pg, action_id), change_rows(self.crm.pg, action_id)


@pytest.fixture
def scene(crm: Crm) -> Scene:
    return Scene(crm)


Call = Callable[[Browser, str], httpx.Response]
ON_AN_ACTION: dict[str, Call] = {
    "read": read,
    "history": history,
    "change": lambda b, i: change(b, i, DONE),
    "edit": lambda b, i: edit(b, i, EDIT),
}


def test_k04_rep_b_on_rep_a_actions_gets_the_answer_of_an_identifier_that_exists_nowhere(
    scene: Scene,
) -> None:
    frozen = {i: scene.frozen(i) for i in (scene.action_a, scene.for_a)}
    for name, call in ON_AN_ACTION.items():
        nowhere = answer(call(scene.rep_b, NOWHERE))
        assert nowhere[0] == 404, name
        for action_id in (scene.action_a, scene.for_a):
            assert answer(call(scene.rep_b, action_id)) == nowhere, name
    assert answer(of_customer(scene.rep_b, scene.customer_a)) == answer(
        of_customer(scene.rep_b, NOWHERE)
    )
    assert answer(of_note(scene.rep_b, scene.note_a)) == answer(of_note(scene.rep_b, NOWHERE))
    assert of_note(scene.rep_b, NOWHERE).status_code == 404
    assert {i: scene.frozen(i) for i in frozen} == frozen


def test_k04_rep_b_lists_only_the_actions_of_its_own_customers(scene: Scene) -> None:
    assert ids(every_action(scene.rep_b)) == {scene.action_b, scene.planted}
    # A rep with only its own actions: its list is exactly what it owns on its own customers.
    assert ids(every_action(scene.rep_a)) == {scene.action_a, scene.for_a}
    assert ids(of_customer(scene.rep_a, scene.customer_a)) == {scene.action_a, scene.for_a}
    assert ids(of_note(scene.rep_a, scene.note_a)) == {scene.action_a}


def test_k04_the_manager_reads_every_action(scene: Scene) -> None:
    every = {scene.action_a, scene.for_a, scene.action_b, scene.planted, scene.action_both}
    assert ids(every_action(scene.manager)) == every
    for action_id in every:
        assert ok(read(scene.manager, action_id))["id"] == action_id
        assert items(history(scene.manager, action_id)) == []
    assert ids(of_customer(scene.manager, scene.customer_b)) == {scene.action_b, scene.planted}


@pytest.mark.parametrize("start", [TO_DO, IN_PROGRESS])
@pytest.mark.parametrize("target", [DONE, CANCELLED])
def test_k04_the_manager_closes_a_rep_action_and_the_history_row_names_the_manager(
    scene: Scene, start: str, target: str
) -> None:
    action_id = scene.fresh_a(start)
    shown = ok(change(scene.manager, action_id, target))
    assert shown["status"] == target
    [row] = items(history(scene.manager, action_id))
    assert (row["from_status"], row["to_status"]) == (start, target)
    assert (row["changer_name"], row["by_manager"], row["changed_by_caller"]) == (
        NAMES[MANAGER],
        True,
        True,
    )
    [as_owner] = items(history(scene.rep_a, action_id))
    assert (as_owner["by_manager"], as_owner["changed_by_caller"]) == (True, False)
    [(changer,)] = scene.crm.pg.rows(
        "SELECT changer_subject FROM action_status_change WHERE action_id = %s", (action_id,)
    )
    assert changer == MANAGER
    # The owner and the author are as they were: the change alters only the status.
    row_after = stored(scene.crm.pg, action_id)
    assert (row_after["owner_subject"], row_after["author_subject"]) == (REP_A, REP_A)


@pytest.mark.parametrize("which", ["rep-authored", "manager-authored"])
def test_k04_the_manager_moving_to_in_progress_or_to_do_or_editing_is_refused(
    scene: Scene, which: str
) -> None:
    action_id = scene.action_a if which == "rep-authored" else scene.for_a
    for start, target in ((TO_DO, IN_PROGRESS), (IN_PROGRESS, TO_DO), (DONE, TO_DO)):
        set_status(scene.crm.pg, action_id, start)
        before = scene.frozen(action_id)
        assert status_and_json(change(scene.manager, action_id, target)) == NOT_PERMITTED
        assert scene.frozen(action_id) == before, (which, start, target)
    before = scene.frozen(action_id)
    assert status_and_json(edit(scene.manager, action_id, EDIT)) == NOT_PERMITTED
    assert scene.frozen(action_id) == before
    assert change_count(scene.crm.pg) == 0


def test_k04_contrast_the_manager_on_one_action_done_accepted_in_progress_refused(
    scene: Scene,
) -> None:
    refused, accepted = scene.fresh_a(), scene.fresh_a()
    assert status_and_json(change(scene.manager, refused, IN_PROGRESS)) == NOT_PERMITTED
    assert ok(change(scene.manager, accepted, DONE))["status"] == DONE
    assert stored(scene.crm.pg, refused)["status"] == TO_DO


def test_k04_the_owner_rep_moves_the_action_the_manager_created_for_it(scene: Scene) -> None:
    for target in (IN_PROGRESS, DONE, TO_DO, CANCELLED, TO_DO):
        assert ok(change(scene.rep_a, scene.for_a, target))["status"] == target
    rows = items(history(scene.rep_a, scene.for_a))
    assert [(r["to_status"], r["changed_by_caller"], r["by_manager"]) for r in rows] == [
        (IN_PROGRESS, True, False),
        (DONE, True, False),
        (TO_DO, True, False),
        (CANCELLED, True, False),
        (TO_DO, True, False),
    ]


def test_k04_the_owner_rep_edits_its_own_action_and_nothing_else_of_it_changes(
    scene: Scene,
) -> None:
    ok(change(scene.rep_a, scene.action_a, IN_PROGRESS))
    before, changes = stored(scene.crm.pg, scene.action_a), change_rows(scene.crm.pg)
    shown = ok(edit(scene.rep_a, scene.action_a, EDIT))
    assert (shown["description"], shown["due_date"]) == (EDIT["description"], EDIT["due_date"])
    after = stored(scene.crm.pg, scene.action_a)
    assert (after["description"], after["due_date"]) == (EDIT["description"], EDIT["due_date"])
    kept = ("note_id", "customer_id", "owner_subject", "author_subject", "status", "by_manager")
    assert {k: after[k] for k in (*kept, "created_at")} == {
        k: before[k] for k in (*kept, "created_at")
    }
    assert change_rows(scene.crm.pg) == changes


def test_k04_nobody_edits_the_text_of_an_action_it_does_not_both_own_and_author(
    scene: Scene,
) -> None:
    before = scene.frozen(scene.for_a)
    # Rep A owns it, the manager wrote it: neither is both (G-9 A).
    assert status_and_json(edit(scene.rep_a, scene.for_a, EDIT)) == NOT_PERMITTED
    assert status_and_json(edit(scene.manager, scene.for_a, EDIT)) == NOT_PERMITTED
    assert scene.frozen(scene.for_a) == before


def test_k04_the_rep_and_manager_caller_moves_its_own_freely_and_only_closes_rep_b_action(
    scene: Scene,
) -> None:
    for target in (IN_PROGRESS, TO_DO, DONE, TO_DO):
        assert ok(change(scene.both, scene.action_both, target))["status"] == target
    assert ok(edit(scene.both, scene.action_both, EDIT))["description"] == EDIT["description"]
    before = scene.frozen(scene.action_b)
    assert status_and_json(change(scene.both, scene.action_b, IN_PROGRESS)) == NOT_PERMITTED
    assert status_and_json(edit(scene.both, scene.action_b, EDIT)) == NOT_PERMITTED
    assert scene.frozen(scene.action_b) == before
    assert ok(change(scene.both, scene.action_b, CANCELLED))["status"] == CANCELLED


def test_k04_the_administrator_role_less_and_no_session_callers_are_refused(
    scene: Scene,
) -> None:
    rows, changes = action_rows(scene.crm.pg), change_rows(scene.crm.pg)
    for caller, status in ((scene.admin, 403), (scene.role_less, 403), (scene.anonymous, 401)):
        calls: list[httpx.Response] = [
            every_action(caller),
            of_customer(caller, scene.customer_a),
            of_note(caller, scene.note_a),
            *(call(caller, scene.action_a) for call in ON_AN_ACTION.values()),
            create(caller, body(scene.note_a)),
        ]
        assert [r.status_code for r in calls] == [status] * len(calls)
    assert (action_rows(scene.crm.pg), change_rows(scene.crm.pg)) == (rows, changes)


def test_k04_the_planted_action_is_listed_to_the_customer_owner_and_not_to_its_owner(
    scene: Scene,
) -> None:
    assert scene.planted in ids(every_action(scene.rep_b))
    assert scene.planted in ids(of_customer(scene.rep_b, scene.customer_b))
    assert scene.planted in ids(of_note(scene.rep_b, scene.note_b))
    assert ok(read(scene.rep_b, scene.planted))["owned_by_caller"] is False
    assert scene.planted not in ids(every_action(scene.rep_a))
    assert answer(read(scene.rep_a, scene.planted)) == answer(read(scene.rep_a, NOWHERE))
    # Rep A owns it but cannot reach it: its change is the missing action's answer.
    before = scene.frozen(scene.planted)
    assert answer(change(scene.rep_a, scene.planted, DONE)) == answer(
        change(scene.rep_a, NOWHERE, DONE)
    )
    # Rep B reads it and does not own it: its change is refused, not missing (Q-B A).
    assert status_and_json(change(scene.rep_b, scene.planted, DONE)) == NOT_PERMITTED
    assert status_and_json(edit(scene.rep_b, scene.planted, EDIT)) == NOT_PERMITTED
    assert scene.frozen(scene.planted) == before


def test_k04_contrast_the_owner_and_rep_b_on_the_same_action_and_change(scene: Scene) -> None:
    refused = change(scene.rep_b, scene.action_a, DONE)
    assert answer(refused) == answer(change(scene.rep_b, NOWHERE, DONE))
    assert ok(change(scene.rep_a, scene.action_a, DONE))["status"] == DONE
