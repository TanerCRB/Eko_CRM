"""EKO-4-02 K-03 (glossary *Visit states*, VIS-10, VIS-13; gate 1 G-1 A, G-2 A, G-3 A, Q-1 A, Q-4 A,
A-6, A-7 A): cancel, the delete choices and "did not happen" end only in the permitted states and
remove no row; Cancelled is a stored fact that takes precedence over the clock, and it is final;
a Held visit can only be cancelled.

There is no delete operation (A-6): the SPA's delete prompt sends the cancel or the reschedule,
and a `DELETE` is refused as a method the path does not serve. "Did not happen" is the same cancel
operation (no reason is stored). The application's clock is a fake of its own, apart from the
login's. Runtime, on real PostgreSQL and the OIDC stub; every value is synthetic.
"""

import time
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from typing import Any

import pytest

from tests.runtime.eko201.conftest import Browser, FakeClock
from tests.runtime.eko301.conftest import REP_A, Crm
from tests.runtime.eko303.conftest import END_WAITING, waiting_inserts
from tests.runtime.eko305.conftest import read_json
from tests.runtime.eko401.conftest import (
    RESTORE_FIRST,
    all_visits,
    customer,
    items,
    period,
    planned,
    raw_visit_row,
    read_visit,
    status_and_json,
    stored_visit,
    visit_body,
    visit_count,
    visit_url,
)
from tests.runtime.eko402.conftest import (
    CANCELLED,
    DAY,
    HELD,
    cancel,
    change_body,
    edit,
    ok,
    reschedule,
    times_body,
)
from tests.runtime.eko406.conftest import plant_archived

pytestmark = pytest.mark.runtime

# 10:00 to 11:00 Warsaw (CET) on DAY is 09:00Z to 10:00Z.
ENDS_AT = datetime(2026, 11, 30, 10, 0, tzinfo=UTC)
BEFORE = datetime(2026, 11, 30, 8, 0, tzinfo=UTC)


class Scene:
    def __init__(self, crm: Crm) -> None:
        self.crm = crm
        self.clock = FakeClock(BEFORE)
        crm.app.state.clock = self.clock
        self.rep_a: Browser = crm.login(REP_A, ["rep"])
        self.customer_id = customer(self.rep_a, "Gospodarstwo K03 402")

    def visit(self, **fields: Any) -> str:
        created = planned(
            self.rep_a, visit_body(self.customer_id, (DAY, "10:00"), (DAY, "11:00"), **fields)
        )
        assert created["state"] == "planned"
        identifier: str = created["id"]
        return identifier

    def raw(self, visit_id: str) -> str:
        return raw_visit_row(self.crm.pg, visit_id)

    def states(self, visit_id: str) -> set[str]:
        """The state the by-id read, the all-visits list and the day's list answer."""
        found = {read_visit(self.rep_a, visit_id).json()["state"]}
        for listed in (all_visits(self.rep_a), period(self.rep_a, DAY)):
            found |= {item["state"] for item in items(listed) if item["id"] == visit_id}
        return found


@pytest.fixture
def scene(crm: Crm) -> Scene:
    return Scene(crm)


def test_k03_a_cancelled_visit_reads_cancelled_everywhere_and_keeps_its_row(scene: Scene) -> None:
    visit_id = scene.visit(own_address="Pole przy lesie")
    before = stored_visit(scene.crm.pg, visit_id)
    shown = ok(cancel(scene.rep_a, visit_id))
    assert shown["state"] == "cancelled"
    assert scene.states(visit_id) == {"cancelled"}
    after = stored_visit(scene.crm.pg, visit_id)
    assert after["cancelled"] is True
    kept = ("id", "customer_id", "owner_subject", "starts_at", "ends_at", "own_address", "moved")
    assert {k: after[k] for k in kept} == {k: before[k] for k in kept}
    assert visit_count(scene.crm.pg) == 1
    # Cancelled takes precedence over the clock: past its end it is still not Held.
    scene.clock.at = datetime(2026, 12, 5, 12, 0, tzinfo=UTC)
    assert scene.states(visit_id) == {"cancelled"}


def test_k03_contrast_the_same_visit_uncancelled_turns_held_with_the_clock(scene: Scene) -> None:
    visit_id = scene.visit()
    scene.clock.at = datetime(2026, 12, 5, 12, 0, tzinfo=UTC)
    assert scene.states(visit_id) == {"held"}


@pytest.mark.parametrize("same_start", [True, False], ids=["same-start", "new-start"])
def test_k03_reschedule_leaves_the_visit_planned_and_always_sets_moved(
    scene: Scene, same_start: bool
) -> None:
    visit_id = scene.visit()
    start = (DAY, "10:00") if same_start else (DAY, "14:00")
    end = (DAY, "11:00") if same_start else (DAY, "15:00")
    shown = ok(reschedule(scene.rep_a, visit_id, times_body(start, end)))
    assert (shown["state"], shown["moved"]) == ("planned", True)
    assert stored_visit(scene.crm.pg, visit_id)["moved"] is True
    assert visit_count(scene.crm.pg) == 1


def test_k03_a_delete_is_refused_and_changes_nothing(scene: Scene) -> None:
    visit_id = scene.visit()
    before = scene.raw(visit_id)
    for body in (None, {}, {"choice": "cancel"}):
        response = scene.rep_a.send("DELETE", visit_url(visit_id), json=body)
        assert response.status_code == 405, response.text
    assert scene.raw(visit_id) == before
    assert scene.states(visit_id) == {"planned"}
    assert visit_count(scene.crm.pg) == 1


def test_k03_did_not_happen_turns_a_held_visit_cancelled(scene: Scene) -> None:
    visit_id = scene.visit()
    scene.clock.at = ENDS_AT
    assert scene.states(visit_id) == {"held"}
    shown = ok(cancel(scene.rep_a, visit_id))
    assert shown["state"] == "cancelled"
    assert scene.states(visit_id) == {"cancelled"}


def test_k03_a_moved_visit_keeps_moved_when_cancelled(scene: Scene) -> None:
    visit_id = scene.visit()
    ok(edit(scene.rep_a, visit_id, change_body((DAY, "12:00"), (DAY, "13:00"))))
    shown = ok(cancel(scene.rep_a, visit_id))
    assert (shown["state"], shown["moved"]) == ("cancelled", True)
    assert stored_visit(scene.crm.pg, visit_id)["moved"] is True


def test_k03_contrast_an_unmoved_visit_stays_unmoved_when_cancelled(scene: Scene) -> None:
    visit_id = scene.visit()
    shown = ok(cancel(scene.rep_a, visit_id))
    assert (shown["state"], shown["moved"]) == ("cancelled", False)


def held_refusals(scene: Scene, visit_id: str) -> list[tuple[int, Any]]:
    return [
        status_and_json(edit(scene.rep_a, visit_id, change_body((DAY, "12:00"), (DAY, "13:00")))),
        status_and_json(
            reschedule(scene.rep_a, visit_id, times_body((DAY, "12:00"), (DAY, "13:00")))
        ),
        status_and_json(edit(scene.rep_a, visit_id, change_body(own_address="Nowe pole"))),
        status_and_json(edit(scene.rep_a, visit_id, change_body((DAY, "10:00"), (DAY, "12:00")))),
    ]


def test_k03_a_held_visit_refuses_every_change_but_cancel(scene: Scene) -> None:
    visit_id = scene.visit()
    # The end equal to "now" is Held (`ends_at <= now`).
    scene.clock.at = ENDS_AT
    before = scene.raw(visit_id)
    assert held_refusals(scene, visit_id) == [HELD] * 4
    assert scene.raw(visit_id) == before


def test_k03_contrast_one_second_before_the_end_the_same_move_succeeds(scene: Scene) -> None:
    visit_id = scene.visit()
    scene.clock.at = ENDS_AT.replace(hour=9, minute=59, second=59)
    shown = ok(edit(scene.rep_a, visit_id, change_body((DAY, "12:00"), (DAY, "13:00"))))
    assert shown["moved"] is True


def test_k03_a_cancelled_visit_is_final(scene: Scene) -> None:
    visit_id = scene.visit()
    # Contrast: before it was cancelled, the same visit accepted a move.
    ok(edit(scene.rep_a, visit_id, change_body((DAY, "10:30"), (DAY, "11:00"))))
    cancelled = ok(cancel(scene.rep_a, visit_id))
    before = scene.raw(visit_id)
    refusals = [
        status_and_json(edit(scene.rep_a, visit_id, change_body((DAY, "12:00"), (DAY, "13:00")))),
        status_and_json(edit(scene.rep_a, visit_id, change_body(own_address="Nowe pole"))),
        status_and_json(
            reschedule(scene.rep_a, visit_id, times_body((DAY, "12:00"), (DAY, "13:00")))
        ),
    ]
    assert refusals == [CANCELLED] * 3
    # A second cancel ("did not happen" included) answers the unchanged visit (A-7 A).
    assert status_and_json(cancel(scene.rep_a, visit_id)) == (200, cancelled)
    assert scene.rep_a.send("DELETE", visit_url(visit_id)).status_code == 405
    assert scene.raw(visit_id) == before
    scene.clock.at = datetime(2026, 12, 5, 12, 0, tzinfo=UTC)
    assert status_and_json(cancel(scene.rep_a, visit_id))[0] == 200
    assert scene.raw(visit_id) == before
    assert scene.states(visit_id) == {"cancelled"}


def test_k03_contrast_did_not_happen_changes_a_held_visit_but_not_a_cancelled_one(
    scene: Scene,
) -> None:
    held, done = scene.visit(), scene.visit()
    ok(cancel(scene.rep_a, done))
    scene.clock.at = ENDS_AT
    held_before, done_before = scene.raw(held), scene.raw(done)
    ok(cancel(scene.rep_a, held))
    ok(cancel(scene.rep_a, done))
    assert scene.raw(held) != held_before
    assert scene.raw(done) == done_before


def test_k03_edge_a_visit_in_progress_can_be_moved_and_cancelled(scene: Scene) -> None:
    moving, cancelling = scene.visit(), scene.visit()
    scene.clock.at = ENDS_AT.replace(hour=9, minute=30)
    assert (
        ok(edit(scene.rep_a, moving, change_body((DAY, "10:00"), (DAY, "12:00"))))["state"]
        == "planned"
    )
    assert ok(cancel(scene.rep_a, cancelling))["state"] == "cancelled"


def test_k03_edge_a_double_cancel_changes_nothing_the_second_time(scene: Scene) -> None:
    visit_id = scene.visit()
    first = cancel(scene.rep_a, visit_id)
    assert ok(first)["state"] == "cancelled"
    after_first = scene.raw(visit_id)
    second = cancel(scene.rep_a, visit_id)
    assert status_and_json(first) == status_and_json(second)
    assert scene.raw(visit_id) == after_first


def test_k03_edge_the_cancelled_visit_is_still_selected_by_its_last_start(scene: Scene) -> None:
    visit_id = scene.visit()
    ok(edit(scene.rep_a, visit_id, change_body(("2026-12-02", "10:00"), ("2026-12-02", "11:00"))))
    ok(cancel(scene.rep_a, visit_id))
    assert [i["id"] for i in items(period(scene.rep_a, "2026-12-02"))] == [visit_id]
    assert items(period(scene.rep_a, DAY)) == []


def test_k03_edge_an_archived_customers_visit_is_cancelled_but_not_moved(scene: Scene) -> None:
    moving, cancelling = scene.visit(), scene.visit()
    # Archived past the application: since EKO-4-06 the archive cancels its Planned visits, so a
    # Planned visit of an archived customer is the A-2 legacy state or the #319 race (A-3 A).
    plant_archived(scene.crm.pg, scene.customer_id, scene.clock.now())
    assert read_json(scene.rep_a, scene.customer_id)["archived"] is True
    before = scene.raw(moving)
    assert [
        status_and_json(edit(scene.rep_a, moving, change_body((DAY, "12:00"), (DAY, "13:00")))),
        status_and_json(
            reschedule(scene.rep_a, moving, times_body((DAY, "12:00"), (DAY, "13:00")))
        ),
    ] == [RESTORE_FIRST] * 2
    assert scene.raw(moving) == before
    assert ok(cancel(scene.rep_a, cancelling))["state"] == "cancelled"


def test_k03_edge_the_visit_row_count_never_falls(scene: Scene) -> None:
    visit_id = scene.visit()
    counts = [visit_count(scene.crm.pg)]
    ok(edit(scene.rep_a, visit_id, change_body((DAY, "12:00"), (DAY, "13:00"))))
    counts.append(visit_count(scene.crm.pg))
    ok(reschedule(scene.rep_a, visit_id, times_body((DAY, "14:00"), (DAY, "15:00"))))
    counts.append(visit_count(scene.crm.pg))
    ok(cancel(scene.rep_a, visit_id))
    counts.append(visit_count(scene.crm.pg))
    scene.rep_a.send("DELETE", visit_url(visit_id))
    counts.append(visit_count(scene.crm.pg))
    assert counts == [1, 1, 1, 1, 1]


def test_k03_edge_a_move_waiting_on_a_cancel_is_refused_and_never_makes_it_planned(
    scene: Scene,
) -> None:
    """The cancel holds the row when the move arrives; the move's state is judged on the row its
    own scoped statement selects once the cancel commits, never on an earlier read."""
    visit_id = scene.visit()
    with scene.crm.pg.connect(autocommit=False) as holder:
        holder.execute("UPDATE visit SET cancelled = true WHERE id = %s", (visit_id,))
        with ThreadPoolExecutor(max_workers=1) as pool:
            move = pool.submit(
                edit, scene.rep_a, visit_id, change_body((DAY, "12:00"), (DAY, "13:00"))
            )
            try:
                deadline = time.monotonic() + 20
                while time.monotonic() < deadline and waiting_inserts(scene.crm) != 1:
                    assert not move.done(), move.result().text
                    time.sleep(0.05)
                assert waiting_inserts(scene.crm) == 1, "the move never waited on the cancel"
                holder.commit()
                moved = move.result(timeout=60)
            finally:
                if not move.done():
                    scene.crm.pg.rows(END_WAITING)
    assert status_and_json(moved) == CANCELLED
    row = stored_visit(scene.crm.pg, visit_id)
    assert row["cancelled"] is True
    assert row["starts_at"] == datetime(2026, 11, 30, 9, 0, tzinfo=UTC)
    assert scene.states(visit_id) == {"cancelled"}
