"""EKO-4-06 K-02 (CUS-9, ACT-2, ACT-3; gate 1 G-2 A, G-3 A; the EKO-4-06 addendum's ADR-0003-C51):
archiving a customer sets every To do and In progress action of it to Cancelled, each with exactly
one history row recording its real previous status, the archiving user, that user's manager mark
and the archive instant; Done and Cancelled actions are not touched.

The status is judged in the statement that writes it (G-8 A): the owner's change of an action to
Done is committed on another connection just before the archive's action statement runs, through
the EKO-4-04 K-03 instrumentation on the application's own engine, and that action keeps Done.
Runtime, on real PostgreSQL and the OIDC stub; every value is synthetic.
"""

from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest

from app.domain.actions import ActionStatus
from tests.runtime.eko201.conftest import Browser, FakeClock
from tests.runtime.eko301.conftest import MANAGER, REP_A, REP_B, Crm
from tests.runtime.eko305.conftest import archive, read_json
from tests.runtime.eko401.conftest import customer
from tests.runtime.eko404 import (
    test_eko404_k03_only_glossary_transitions_each_with_one_history_row as eko404_k03,
)
from tests.runtime.eko404.conftest import (
    CANCELLED,
    DONE,
    IN_PROGRESS,
    TO_DO,
    body,
    change,
    change_rows,
    create,
    created_id,
    history,
    items,
    ok,
    own_note,
    plant_action,
    raw_action,
    read,
)
from tests.runtime.eko406.conftest import action_but_status, archived_at, change_rows_of

pytestmark = pytest.mark.runtime

# 10:00 Warsaw (CET) on 2026-12-10; the actions are set up an hour earlier.
NOW = datetime(2026, 12, 10, 9, 0, tzinfo=UTC)
SET_UP = NOW - timedelta(hours=1)
YESTERDAY = "2026-12-09"
ChangeBeforeTheUpdate = eko404_k03.ChangeBeforeTheUpdate


class Actions:
    """One customer's actions of K-02: (a) To do due yesterday; (b) In progress with its prior
    history row; (c) To do with no due date, created by the manager; (d) Done; (e) Cancelled."""

    def __init__(self, rep_a: Browser, manager: Browser, customer_id: str) -> None:
        note = own_note(rep_a, customer_id, "Notatka K02 406")
        manager_note = own_note(manager, customer_id, "Notatka kierownika K02 406")
        self.overdue = created_id(create(rep_a, body(note, "Akcja a", due_date=YESTERDAY)))
        self.in_progress = created_id(create(rep_a, body(note, "Akcja b")))
        ok(change(rep_a, self.in_progress, IN_PROGRESS))
        self.by_manager = created_id(create(manager, body(manager_note, "Akcja c")))
        self.done = created_id(create(rep_a, body(note, "Akcja d")))
        ok(change(rep_a, self.done, DONE))
        self.cancelled = created_id(create(rep_a, body(note, "Akcja e")))
        ok(change(rep_a, self.cancelled, CANCELLED))

    @property
    def open(self) -> list[str]:
        return [self.overdue, self.in_progress, self.by_manager]

    @property
    def closed(self) -> list[str]:
        return [self.done, self.cancelled]


class Scene:
    def __init__(self, crm: Crm) -> None:
        self.crm = crm
        self.clock = FakeClock(SET_UP)
        crm.app.state.clock = self.clock
        self.rep_a: Browser = crm.login(REP_A, ["rep"])
        self.manager: Browser = crm.login(MANAGER, ["manager"])

    def customer_with_actions(self, name: str) -> tuple[str, Actions]:
        customer_id = customer(self.rep_a, name)
        found = Actions(self.rep_a, self.manager, customer_id)
        self.clock.at = NOW
        return customer_id, found


@pytest.fixture
def scene(crm: Crm) -> Scene:
    return Scene(crm)


def history_of(browser: Browser, action_id: str) -> list[dict[str, Any]]:
    return items(history(browser, action_id))


def transitions(browser: Browser, action_id: str) -> list[tuple[str, str]]:
    return [(r["from_status"], r["to_status"]) for r in history_of(browser, action_id)]


def assert_archive_cancelled_the_open_actions(
    scene: Scene, archiver: Browser, customer_id: str, actions: Actions, *, by: str, mark: bool
) -> None:
    pg = scene.crm.pg
    kept = {a: action_but_status(pg, a) for a in actions.open}
    closed = {a: raw_action(pg, a) for a in actions.closed}
    closed_history = {a: change_rows(pg, a) for a in actions.closed}

    answered = archive(archiver, customer_id)
    assert answered.status_code == 200, answered.text[:300]

    shown = {a: ok(read(scene.rep_a, a)) for a in actions.open}
    assert {a: (s["status"], s["overdue"]) for a, s in shown.items()} == dict.fromkeys(
        actions.open, (CANCELLED, False)
    )
    assert transitions(scene.rep_a, actions.overdue) == [(TO_DO, CANCELLED)]
    assert transitions(scene.rep_a, actions.by_manager) == [(TO_DO, CANCELLED)]
    assert transitions(scene.rep_a, actions.in_progress) == [
        (TO_DO, IN_PROGRESS),
        (IN_PROGRESS, CANCELLED),
    ]
    at = archived_at(pg, customer_id)
    assert at == NOW
    for action_id in actions.open:
        last = history_of(scene.rep_a, action_id)[-1]
        assert last["changed_by_caller"] is (by == REP_A)
        assert last["by_manager"] is mark
        assert datetime.fromisoformat(last["changed_at"]) == at
        stored = change_rows_of(pg, action_id)[-1]
        assert (stored["changer_subject"], stored["by_manager"]) == (by, mark)
    assert {a: action_but_status(pg, a) for a in actions.open} == kept
    assert {a: raw_action(pg, a) for a in actions.closed} == closed
    assert {a: change_rows(pg, a) for a in actions.closed} == closed_history


def test_k02_a_reps_archive_cancels_the_open_actions_each_with_one_history_row(
    scene: Scene,
) -> None:
    customer_id, actions = scene.customer_with_actions("Gospodarstwo K02 406")
    assert_archive_cancelled_the_open_actions(
        scene, scene.rep_a, customer_id, actions, by=REP_A, mark=False
    )


def test_k02_a_manager_only_archive_records_the_manager_as_the_changer(scene: Scene) -> None:
    customer_id, actions = scene.customer_with_actions("Gospodarstwo K02 Y")
    assert_archive_cancelled_the_open_actions(
        scene, scene.manager, customer_id, actions, by=MANAGER, mark=True
    )


def test_k02_contrast_an_overdue_to_do_action_reads_cancelled_and_not_overdue_after(
    scene: Scene,
) -> None:
    customer_id, actions = scene.customer_with_actions("Gospodarstwo K02 przed")
    before = ok(read(scene.rep_a, actions.overdue))
    assert (before["status"], before["overdue"]) == (TO_DO, True)
    assert archive(scene.rep_a, customer_id).status_code == 200
    after = ok(read(scene.rep_a, actions.overdue))
    assert (after["status"], after["overdue"]) == (CANCELLED, False)


def test_k02_contrast_in_progress_is_cancelled_while_done_is_not(scene: Scene) -> None:
    customer_id, actions = scene.customer_with_actions("Gospodarstwo K02 kontrast")
    assert archive(scene.rep_a, customer_id).status_code == 200
    assert ok(read(scene.rep_a, actions.in_progress))["status"] == CANCELLED
    assert ok(read(scene.rep_a, actions.done))["status"] == DONE


@pytest.fixture
def interleaved(crm: Crm, scene: Scene) -> Iterator[tuple[ChangeBeforeTheUpdate, str, Actions]]:
    customer_id, actions = scene.customer_with_actions("Gospodarstwo K02 wyścig")
    installed = ChangeBeforeTheUpdate(
        crm.app.state.database.engine, crm, actions.in_progress, ActionStatus.DONE
    )
    try:
        yield installed, customer_id, actions
    finally:
        installed.remove()


def test_k02_edge_an_owners_done_committed_just_before_the_archive_write_is_kept(
    scene: Scene, interleaved: tuple[ChangeBeforeTheUpdate, str, Actions]
) -> None:
    hook, customer_id, actions = interleaved
    assert archive(scene.rep_a, customer_id).status_code == 200
    assert hook.fired == 1
    assert hook.answered is not None
    assert ok(read(scene.rep_a, actions.in_progress))["status"] == DONE
    assert transitions(scene.rep_a, actions.in_progress) == [
        (TO_DO, IN_PROGRESS),
        (IN_PROGRESS, DONE),
    ]
    assert ok(read(scene.rep_a, actions.overdue))["status"] == CANCELLED


def test_k02_edge_a_customer_with_no_actions_archives_as_before(scene: Scene) -> None:
    customer_id = customer(scene.rep_a, "Gospodarstwo K02 pusty")
    answered = archive(scene.rep_a, customer_id)
    assert answered.status_code == 200, answered.text[:300]
    assert answered.json() == read_json(scene.rep_a, customer_id)
    assert change_rows(scene.crm.pg) == []


def test_k02_edge_one_action_alone_is_cancelled(scene: Scene) -> None:
    customer_id = customer(scene.rep_a, "Gospodarstwo K02 jedna")
    only = created_id(create(scene.rep_a, body(own_note(scene.rep_a, customer_id), "Jedyna")))
    assert archive(scene.rep_a, customer_id).status_code == 200
    assert transitions(scene.rep_a, only) == [(TO_DO, CANCELLED)]


def test_k02_edge_an_action_reopened_before_the_archive_is_cancelled_again_with_a_third_row(
    scene: Scene,
) -> None:
    customer_id = customer(scene.rep_a, "Gospodarstwo K02 wznowiona")
    reopened = created_id(create(scene.rep_a, body(own_note(scene.rep_a, customer_id), "Wróć")))
    ok(change(scene.rep_a, reopened, CANCELLED))
    ok(change(scene.rep_a, reopened, TO_DO))
    assert archive(scene.rep_a, customer_id).status_code == 200
    assert transitions(scene.rep_a, reopened) == [
        (TO_DO, CANCELLED),
        (CANCELLED, TO_DO),
        (TO_DO, CANCELLED),
    ]


def test_k02_an_action_another_subject_owns_on_the_archived_customer_is_cancelled(
    scene: Scene,
) -> None:
    """Q-C A: every action of the archived customer, whoever owns it (reachable only after
    reassignment, so planted)."""
    customer_id = customer(scene.rep_a, "Gospodarstwo K02 dryf")
    note = own_note(scene.rep_a, customer_id)
    drifted = plant_action(scene.crm.pg, note, REP_B, REP_B, status=IN_PROGRESS)
    assert archive(scene.rep_a, customer_id).status_code == 200
    [row] = change_rows_of(scene.crm.pg, drifted)
    assert (row["from_status"], row["to_status"], row["changer_subject"]) == (
        IN_PROGRESS,
        CANCELLED,
        REP_A,
    )
