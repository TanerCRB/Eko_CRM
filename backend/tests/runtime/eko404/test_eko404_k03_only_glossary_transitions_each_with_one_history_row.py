"""EKO-4-04 K-03 (ACT-2; the EKO-4-04 addendum's ADR-0003-C48; gate 1 G-8 A, G-11 A): only the
glossary's transitions are accepted, and each accepted change, and only that, adds one history row
naming who made it and when.

Every case is run by the owning rep, so no role limit of K-04 can be what refuses a transition. The
full 4 x 4 matrix starts from planted stored statuses. Under G-8 A the transition is judged against
the status the writing statement finds: two changes from In progress, to Done and to Cancelled,
are interleaved deterministically through a listener on the application's own engine (the EKO-4-07
technique), and the second is refused. Runtime, on real PostgreSQL and the OIDC stub; every value is
synthetic.
"""

import itertools
import json
import uuid
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from sqlalchemy import Connection, Engine, event

from app.data.actions import ActionStore
from app.domain.actions import ActionStatus
from app.domain.caller import Caller, Role
from app.services import actions as service
from tests.runtime.eko201.conftest import Browser, FakeClock
from tests.runtime.eko301.conftest import REP_A, Crm
from tests.runtime.eko305.conftest import archive
from tests.runtime.eko401.conftest import customer, status_and_json
from tests.runtime.eko403.conftest import set_display_name
from tests.runtime.eko404.conftest import (
    ACCEPTED,
    CANCELLED,
    DONE,
    IN_PROGRESS,
    SORTED_CHANGE_KEYS,
    TO_DO,
    TRANSITION_REFUSED,
    body,
    change,
    change_count,
    change_rows,
    create,
    created_id,
    history,
    items,
    ok,
    own_note,
    raw_action,
    set_status,
    stored,
)
from tests.support.frontend_contract import ACTION_STATUSES

pytestmark = pytest.mark.runtime

START = datetime(2026, 12, 1, 8, 0, tzinfo=UTC)
NAME_A = "Anna Statusowa"
PAIRS = list(itertools.product(ACTION_STATUSES, repeat=2))
REFUSED = [pair for pair in PAIRS if pair not in ACCEPTED]
ACTION_UPDATE = "UPDATE action SET "


class Scene:
    def __init__(self, crm: Crm) -> None:
        self.crm = crm
        self.clock = FakeClock(START)
        crm.app.state.clock = self.clock
        self.rep_a: Browser = crm.login(REP_A, ["rep"])
        set_display_name(crm.pg, REP_A, NAME_A)
        self.customer_a = customer(self.rep_a, "Gospodarstwo K03 404")
        self.note_a = own_note(self.rep_a, self.customer_a)

    def action(self, status: str = TO_DO) -> str:
        action_id = created_id(create(self.rep_a, body(self.note_a)))
        if status != TO_DO:
            set_status(self.crm.pg, action_id, status)
        return action_id


@pytest.fixture
def scene(crm: Crm) -> Scene:
    return Scene(crm)


def test_k03_assumption_the_glossary_has_exactly_eight_transitions() -> None:
    assert len(ACCEPTED) == 8
    assert len(REFUSED) == 8
    assert all(stored != target for stored, target in ACCEPTED)


@pytest.mark.parametrize(("stored_status", "target"), sorted(ACCEPTED))
def test_k03_every_glossary_transition_is_accepted_with_one_history_row(
    scene: Scene, stored_status: str, target: str
) -> None:
    action_id = scene.action(stored_status)
    shown = ok(change(scene.rep_a, action_id, target))
    assert shown["status"] == target
    assert stored(scene.crm.pg, action_id)["status"] == target
    [row] = items(history(scene.rep_a, action_id))
    assert sorted(row) == SORTED_CHANGE_KEYS
    assert (row["from_status"], row["to_status"]) == (stored_status, target)
    assert (row["changer_name"], row["changed_by_caller"], row["by_manager"]) == (
        NAME_A,
        True,
        False,
    )
    assert datetime.fromisoformat(row["changed_at"]) == START
    assert len(change_rows(scene.crm.pg, action_id)) == 1


@pytest.mark.parametrize(("stored_status", "target"), REFUSED)
def test_k03_every_other_transition_is_refused_and_changes_nothing(
    scene: Scene, stored_status: str, target: str
) -> None:
    action_id = scene.action(stored_status)
    before = raw_action(scene.crm.pg, action_id)
    refused = change(scene.rep_a, action_id, target)
    assert status_and_json(refused) == TRANSITION_REFUSED
    assert raw_action(scene.crm.pg, action_id) == before
    assert change_count(scene.crm.pg) == 0
    assert items(history(scene.rep_a, action_id)) == []


@pytest.mark.parametrize("value", ["archived", "", "DONE", "Done", None, 3, ["done"]])
def test_k03_an_unknown_status_value_is_a_422(scene: Scene, value: Any) -> None:
    action_id = scene.action()
    before = raw_action(scene.crm.pg, action_id)
    refused = change(scene.rep_a, action_id, value)
    assert refused.status_code == 422
    assert [e["loc"] for e in refused.json()["detail"]] == [["body", "status"]]
    assert raw_action(scene.crm.pg, action_id) == before
    assert change_count(scene.crm.pg) == 0


def test_k03_the_cycle_leaves_four_rows_oldest_first_ties_in_recording_order(
    scene: Scene,
) -> None:
    action_id = scene.action()
    instants = [START + timedelta(minutes=m) for m in (5, 9, 9, 12)]
    steps = [(TO_DO, IN_PROGRESS), (IN_PROGRESS, DONE), (DONE, TO_DO), (TO_DO, CANCELLED)]
    for instant, (_, target) in zip(instants, steps, strict=True):
        scene.clock.at = instant
        assert ok(change(scene.rep_a, action_id, target))["status"] == target
    rows = items(history(scene.rep_a, action_id))
    assert [(r["from_status"], r["to_status"]) for r in rows] == steps
    assert [datetime.fromisoformat(r["changed_at"]) for r in rows] == instants
    assert all(r["changer_name"] == NAME_A and r["changed_by_caller"] for r in rows)
    assert len(change_rows(scene.crm.pg, action_id)) == 4


def test_k03_a_new_action_has_no_history_row(scene: Scene) -> None:
    action_id = scene.action()
    assert items(history(scene.rep_a, action_id)) == []
    assert change_count(scene.crm.pg) == 0


def test_k03_contrast_in_progress_to_done_accepted_done_to_in_progress_refused(
    scene: Scene,
) -> None:
    accepted, refused = scene.action(IN_PROGRESS), scene.action(DONE)
    assert ok(change(scene.rep_a, accepted, DONE))["status"] == DONE
    assert status_and_json(change(scene.rep_a, refused, IN_PROGRESS)) == TRANSITION_REFUSED
    assert stored(scene.crm.pg, refused)["status"] == DONE
    assert change_count(scene.crm.pg) == 1


def test_k03_edge_the_action_of_an_archived_customer_changes_status(scene: Scene) -> None:
    assert archive(scene.rep_a, scene.customer_a).status_code == 200
    # Created after the archive (G-5 A; EKO-4-06 G-7 A, A-3 A): the archive cancels open actions.
    action_id = scene.action()
    assert ok(change(scene.rep_a, action_id, DONE))["status"] == DONE
    assert len(items(history(scene.rep_a, action_id))) == 1


class ChangeBeforeTheUpdate:
    """Test instrumentation on the application's own engine: just before the first status
    `UPDATE` of a request runs, the owner's change of the same action to `target` is committed
    through the application's own status-change service on another connection. No sleep, thread
    or polling."""

    def __init__(self, engine: Engine, crm: Crm, action_id: str, target: ActionStatus) -> None:
        self.engine = engine
        self.crm = crm
        self.action_id = action_id
        self.target = target
        self.fired = 0
        self.answered: object = None
        event.listen(engine, "before_cursor_execute", self._before)

    def _before(self, conn: Connection, cursor: Any, statement: str, *rest: Any) -> None:
        if self.fired or not statement.startswith(ACTION_UPDATE):
            return
        self.fired += 1
        owner = Caller(subject=REP_A, name=None, roles=frozenset({Role.REP}))
        store = ActionStore(self.crm.app.state.database)
        self.answered = service.change_status(
            store, owner, uuid.UUID(self.action_id), self.target, FakeClock(START)
        )

    def remove(self) -> None:
        event.remove(self.engine, "before_cursor_execute", self._before)


@pytest.fixture
def interleaved(crm: Crm, scene: Scene) -> Iterator[tuple[ChangeBeforeTheUpdate, str]]:
    action_id = scene.action(IN_PROGRESS)
    installed = ChangeBeforeTheUpdate(
        crm.app.state.database.engine, crm, action_id, ActionStatus.DONE
    )
    try:
        yield installed, action_id
    finally:
        installed.remove()


def test_k03_two_interleaved_changes_from_in_progress_the_second_is_refused(
    scene: Scene, interleaved: tuple[ChangeBeforeTheUpdate, str]
) -> None:
    hook, action_id = interleaved
    refused = change(scene.rep_a, action_id, CANCELLED)
    assert hook.fired == 1
    assert hook.answered is not None
    assert status_and_json(refused) == TRANSITION_REFUSED
    assert stored(scene.crm.pg, action_id)["status"] == DONE
    rows = items(history(scene.rep_a, action_id))
    assert [(r["from_status"], r["to_status"]) for r in rows] == [(IN_PROGRESS, DONE)]
    every = [json.loads(r) for r in change_rows(scene.crm.pg)]
    assert all((r["from_status"], r["to_status"]) in ACCEPTED for r in every), every


def test_k03_contrast_with_no_interleaved_change_in_progress_to_cancelled_is_accepted(
    scene: Scene,
) -> None:
    action_id = scene.action(IN_PROGRESS)
    assert ok(change(scene.rep_a, action_id, CANCELLED))["status"] == CANCELLED
    rows = items(history(scene.rep_a, action_id))
    assert [(r["from_status"], r["to_status"]) for r in rows] == [(IN_PROGRESS, CANCELLED)]
