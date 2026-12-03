"""EKO-4-06 K-05 (CUS-9; gate 1 G-7 A, A-2 A; the EKO-4-06 addendum's ADR-0003-C51): after the
first archive, neither a repeat archive nor a restore changes any visit, action or history; an
archive after a restore applies the effects again.

The effects follow the customer's move from active to archived, not the call: an action created
on the archived customer's note (EKO-4-04 G-5 A) and one its owner reopened survive a repeat
archive and are cancelled by the archive that follows a restore. A customer archived before this
task (planted by SQL) keeps its open records on a repeat archive. Runtime, on real PostgreSQL and
the OIDC stub; every value is synthetic.
"""

from datetime import UTC, datetime, timedelta

import pytest

from tests.runtime.eko201.conftest import Browser, FakeClock
from tests.runtime.eko301.conftest import MANAGER, REP_A, Crm
from tests.runtime.eko305.conftest import archive, restore
from tests.runtime.eko401.conftest import customer
from tests.runtime.eko404.conftest import (
    CANCELLED,
    IN_PROGRESS,
    TO_DO,
    body,
    change,
    change_count,
    create,
    created_id,
    ok,
    own_note,
    read,
)
from tests.runtime.eko406.conftest import (
    archived_at,
    change_rows_of,
    owned_rows,
    plant_archived,
    plant_visit,
    raw_visit,
    stored_flags,
)

pytestmark = pytest.mark.runtime

NOW = datetime(2026, 12, 10, 9, 0, tzinfo=UTC)
LATER = NOW + timedelta(hours=2)
HOUR = timedelta(hours=1)


class Scene:
    """Rep A's customer X with a future and a Held visit, a To do action R and an In progress
    action, archived once by rep A; then N created on X's note and R reopened to To do."""

    def __init__(self, crm: Crm) -> None:
        self.crm = crm
        self.clock = FakeClock(NOW)
        crm.app.state.clock = self.clock
        self.rep_a: Browser = crm.login(REP_A, ["rep"])
        self.manager: Browser = crm.login(MANAGER, ["manager"])
        self.customer = customer(self.rep_a, "Gospodarstwo K05 406")
        pg = crm.pg
        self.future = plant_visit(pg, REP_A, self.customer, NOW + 3 * HOUR, NOW + 4 * HOUR)
        self.held = plant_visit(pg, REP_A, self.customer, NOW - 2 * HOUR, NOW - HOUR)
        self.note = own_note(self.rep_a, self.customer, "Notatka K05 406")
        self.reopened = created_id(create(self.rep_a, body(self.note, "Akcja R")))
        self.in_progress = created_id(create(self.rep_a, body(self.note, "Akcja w toku")))
        ok(change(self.rep_a, self.in_progress, IN_PROGRESS))

        self.first = archive(self.rep_a, self.customer)
        assert self.first.status_code == 200, self.first.text[:300]
        assert stored_flags(pg, self.future) == (False, True)
        assert ok(read(self.rep_a, self.reopened))["status"] == CANCELLED
        self.after_archive = change_count(pg)

        self.added = created_id(create(self.rep_a, body(self.note, "Akcja N")))
        ok(change(self.rep_a, self.reopened, TO_DO))
        self.history_before = change_count(pg)

    def statuses(self) -> dict[str, str]:
        return {
            a: ok(read(self.rep_a, a))["status"]
            for a in (self.added, self.reopened, self.in_progress)
        }


@pytest.fixture
def scene(crm: Crm) -> Scene:
    return Scene(crm)


def test_k05_a_repeat_archive_by_the_rep_and_by_the_manager_changes_nothing_further(
    scene: Scene,
) -> None:
    pg = scene.crm.pg
    visits = {v: raw_visit(pg, v) for v in (scene.future, scene.held)}
    rows = owned_rows(pg)
    scene.clock.at = LATER
    for archiver in (scene.rep_a, scene.manager):
        repeated = archive(archiver, scene.customer)
        assert repeated.status_code == 200
        assert repeated.content == scene.first.content
    assert archived_at(pg, scene.customer) == NOW
    assert scene.statuses() == {
        scene.added: TO_DO,
        scene.reopened: TO_DO,
        scene.in_progress: CANCELLED,
    }
    assert change_count(pg) == scene.history_before
    assert {v: raw_visit(pg, v) for v in visits} == visits
    assert owned_rows(pg) == rows


def test_k05_a_restore_reopens_nothing_and_adds_no_history(scene: Scene) -> None:
    pg = scene.crm.pg
    visits = {v: raw_visit(pg, v) for v in (scene.future, scene.held)}
    restored = restore(scene.rep_a, scene.customer)
    assert restored.status_code == 200
    assert restored.json()["archived"] is False
    assert archived_at(pg, scene.customer) is None
    assert stored_flags(pg, scene.future) == (False, True)
    assert {v: raw_visit(pg, v) for v in visits} == visits
    assert ok(read(scene.rep_a, scene.in_progress))["status"] == CANCELLED
    assert scene.statuses()[scene.added] == TO_DO
    assert scene.statuses()[scene.reopened] == TO_DO
    assert change_count(pg) == scene.history_before


def test_k05_contrast_an_archive_after_the_restore_cancels_n_and_r_again(scene: Scene) -> None:
    pg = scene.crm.pg
    assert restore(scene.rep_a, scene.customer).status_code == 200
    scene.clock.at = LATER
    assert archive(scene.rep_a, scene.customer).status_code == 200
    assert archived_at(pg, scene.customer) == LATER
    assert scene.statuses()[scene.added] == CANCELLED
    assert scene.statuses()[scene.reopened] == CANCELLED
    assert change_count(pg) == scene.history_before + 2
    for action_id, previous in ((scene.added, TO_DO), (scene.reopened, TO_DO)):
        last = change_rows_of(pg, action_id)[-1]
        assert (last["from_status"], last["to_status"]) == (previous, CANCELLED)
        assert datetime.fromisoformat(last["changed_at"]) == LATER
    assert [r["to_status"] for r in change_rows_of(pg, scene.added)] == [CANCELLED]


def test_k05_edge_a_customer_archived_before_this_task_keeps_its_open_records_on_a_repeat(
    scene: Scene,
) -> None:
    pg = scene.crm.pg
    legacy = customer(scene.rep_a, "Gospodarstwo K05 dawne")
    visit = plant_visit(pg, REP_A, legacy, NOW + HOUR, NOW + 2 * HOUR)
    action = created_id(create(scene.rep_a, body(own_note(scene.rep_a, legacy), "Otwarta")))
    plant_archived(pg, legacy, NOW - HOUR)
    history = change_count(pg)
    assert archive(scene.rep_a, legacy).status_code == 200
    assert stored_flags(pg, visit) == (False, False)
    assert ok(read(scene.rep_a, action))["status"] == TO_DO
    assert change_count(pg) == history
