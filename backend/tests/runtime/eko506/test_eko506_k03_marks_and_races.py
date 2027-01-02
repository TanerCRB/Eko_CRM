"""EKO-5-06 K-03 (gate 1, decision 2 A; ADR-0006, the addendum of 2026-12-03): the marks earlier
reassignments left are carried out once by the worker and removed; and a reassignment racing a
running job of the previous owner leaves one event, in the new owner's calendar.

Runtime, on real PostgreSQL 18, the OIDC stub and the Google test double; values are synthetic.
"""

import threading
from datetime import timedelta
from uuid import UUID

import pytest

from app.data.calendar_events import Applied, CalendarEventStore
from tests.runtime.eko301.conftest import REP_A, REP_B
from tests.runtime.eko502.conftest import ENVIRONMENT, cancel, edit, flag, jobs_of, plan, records
from tests.runtime.eko506.conftest import (
    GRANT_A,
    GRANT_B,
    Scene,
    mark_count,
    plant_mark,
    reassigned_before_this_release,
)

pytestmark = pytest.mark.runtime


def test_eko506_k03_a_marked_visits_event_moves_at_the_first_pass(scene: Scene) -> None:
    mirror = scene.mirror
    reassigned_before_this_release(scene, REP_B, REP_A)
    mirror.run()
    assert mirror.calendar.live(GRANT_A) == {}
    assert len(mirror.calendar.live(GRANT_B)) == 1
    assert mark_count(mirror) == 0
    assert flag(scene.rep_b, scene.visit) is False

    mirror.calendar.forget()
    mirror.run()
    assert mirror.calendar.writes() == [], "a second pass moved it again"


def test_eko506_k03_a_marked_visit_back_with_its_owner_keeps_its_event(scene: Scene) -> None:
    """A to B to A before this release: the event never left A's calendar, so it is brought up to
    date, not replaced."""
    mirror = scene.mirror
    plant_mark(mirror, scene.visit, REP_A)
    mirror.pg.rows(
        "UPDATE visit SET starts_at = starts_at + interval '2 hours', "
        "ends_at = ends_at + interval '2 hours' WHERE id = %s RETURNING id",
        (scene.visit,),
    )
    mirror.run()
    [only] = records(mirror.pg, scene.visit)
    event = mirror.calendar.live(GRANT_A)[only["event_id"]]
    assert event.body["start"]["dateTime"].startswith("2026-11-30T12:00")
    assert mark_count(mirror) == 0


def test_eko506_k03_a_marked_visit_cancelled_since_is_only_deleted(scene: Scene) -> None:
    mirror = scene.mirror
    reassigned_before_this_release(scene, REP_B, REP_A)
    mirror.pg.rows("UPDATE visit SET cancelled = true WHERE id = %s RETURNING id", (scene.visit,))
    mirror.run()
    assert mirror.calendar.live(GRANT_A) == mirror.calendar.live(GRANT_B) == {}
    assert len(records(mirror.pg, scene.visit)) == 1
    assert mark_count(mirror) == 0


@pytest.mark.parametrize("since", ["cancelled", "ended"])
@pytest.mark.parametrize("back", [False, True], ids=["a-b", "a-b-a"])
def test_eko506_k03_a_marked_visit_never_sent_and_over_is_not_left_flagged(
    scene: Scene, since: str, back: bool
) -> None:
    """The earlier release ended the visit's unsent create and flagged it; cancelled or ended
    since, the visit has nothing to send or delete, so nothing else would clear the flag."""
    mirror = scene.mirror
    visit = plan(
        scene.rep_a, scene.customer, start=("2026-12-02", "10:00"), end=("2026-12-02", "11:00")
    )
    [record] = records(mirror.pg, visit)
    mirror.pg.rows("DELETE FROM background_job WHERE record_id = %s RETURNING id", (record["id"],))
    mirror.pg.rows(
        "INSERT INTO visit_calendar_sync (visit_id, unsynchronised) VALUES (%s, true) "
        "ON CONFLICT (visit_id) DO UPDATE SET unsynchronised = true RETURNING visit_id",
        (visit,),
    )
    mirror.pg.rows(
        "UPDATE visit SET cancelled = %s, starts_at = starts_at - %s, ends_at = ends_at - %s, "
        "owner_subject = %s WHERE id = %s RETURNING id",
        (
            since == "cancelled", *[timedelta(days=60 if since == "ended" else 0)] * 2,
            REP_A if back else REP_B, visit,
        ),
    )  # fmt: skip
    plant_mark(mirror, visit, REP_A)
    mirror.run()
    assert [r["state"] for r in records(mirror.pg, visit)] == ["deleted"]
    assert jobs_of(mirror.pg, visit) == []
    assert mark_count(mirror) == 0
    assert mirror.calendar.writes() == []
    [(flagged,)] = mirror.pg.rows(
        "SELECT unsynchronised FROM visit_calendar_sync WHERE visit_id = %s", (visit,)
    )
    assert flagged is False


def _held_update(scene: Scene) -> threading.Thread:
    """A's update job stopped at the double, its request received and not answered."""
    mirror = scene.mirror
    mirror.calendar.hold_ids.add(scene.first_event)
    edit(scene.rep_a, scene.visit, start=("2026-11-30", "12:00"), end=("2026-11-30", "13:00"))
    worker = threading.Thread(target=mirror.run)
    worker.start()
    assert mirror.calendar.holding.wait(10), "the update never reached the double"
    return worker


def test_eko506_k03_a_reassignment_during_as_running_update(scene: Scene) -> None:
    mirror = scene.mirror
    worker = _held_update(scene)
    scene.reassign(REP_B)
    mirror.calendar.hold_ids.clear()
    mirror.calendar.release.set()
    worker.join(20)
    mirror.run()
    assert mirror.calendar.live(GRANT_A) == {}
    [event] = mirror.calendar.live(GRANT_B).values()
    assert event.body["start"]["dateTime"].startswith("2026-11-30T12:00")
    assert jobs_of(mirror.pg, scene.visit) == []
    assert flag(scene.rep_b, scene.visit) is False


def test_eko506_k03_an_update_left_behind_the_deletion_is_not_sent(scene: Scene) -> None:
    """A's edit waiting in the queue when the customer moves: only the deletion is sent for A."""
    mirror = scene.mirror
    edit(scene.rep_a, scene.visit, start=("2026-11-30", "12:00"), end=("2026-11-30", "13:00"))
    scene.reassign(REP_B)
    mirror.run()
    assert sorted((r.operation, r.grant) for r in mirror.calendar.writes()) == [
        ("delete", GRANT_A),
        ("insert", GRANT_B),
    ]
    assert flag(scene.rep_b, scene.visit) is False


def test_eko506_k03_a_late_create_of_a_retired_record_is_refused(scene: Scene) -> None:
    """A's create sent and unanswered, its retry claimed and read, then A to B to A commits before
    it is marked sent again: the customer is A's again, and the retired record is not sent."""
    mirror = scene.mirror
    mirror.calendar.script["insert"] = ["store_and_drop"]
    visit = plan(
        scene.rep_a, scene.customer, start=("2026-12-02", "10:00"), end=("2026-12-02", "11:00")
    )
    mirror.run()
    store = mirror.jobs()._store
    [waiting] = records(mirror.pg, visit)
    assert (waiting["state"], waiting["create_sent_at"] is None) == ("pending", False)
    mirror.clock.advance(seconds=1)
    scene.reassign(REP_B)
    mirror.clock.advance(seconds=1)
    scene.reassign(REP_A)
    [left] = [r for r in records(mirror.pg, visit) if r["id"] == waiting["id"]]
    assert left["state"] == "pending", "the record's state alone would refuse it"
    assert store.create_sent(UUID(waiting["id"]), UUID(visit), mirror.clock.now()) is False
    fresh = records(mirror.pg, visit)[-1]
    assert store.create_sent(UUID(fresh["id"]), UUID(visit), mirror.clock.now()) is True


@pytest.mark.parametrize("write", ["times", "deletion"])
def test_eko506_k03_a_change_read_before_the_move_is_not_written_after_it(
    scene: Scene, write: str
) -> None:
    """A poll of A's calendar read the old event, then A to B to A commits: the owner equals the
    record's again, and the change is still not written to the visit."""
    mirror = scene.mirror
    store = CalendarEventStore(mirror.app.state.database, ENVIRONMENT)
    [tracked] = store.read_owner_events(REP_A)
    assert tracked.takes_changes is True
    mirror.calendar.modes["delete"] = "forbidden"
    scene.reassign(REP_B)
    mirror.clock.advance(seconds=1)
    scene.reassign(REP_A)
    visit, now = UUID(scene.visit), mirror.clock.now()
    if write == "times":
        outcome = store.apply_provider_times(
            visit, tracked.record_id, tracked.starts_at + timedelta(hours=1),
            tracked.ends_at + timedelta(hours=1), now, now, tracked.seen,
        )  # fmt: skip
        assert outcome is Applied.NOT_APPLIED
    else:
        assert store.record_awaiting_decision(visit, tracked.record_id, now) is False
    assert [e.takes_changes for e in store.read_owner_events(REP_A)] == [False]


def test_eko506_k03_a_cancel_after_the_move_queues_one_deletion_per_event(scene: Scene) -> None:
    mirror = scene.mirror
    mirror.calendar.modes["delete"] = "forbidden"
    scene.reassign(REP_B)
    mirror.run()
    cancel(scene.rep_b, scene.visit)
    queued = [(j["kind"], j["record_id"]) for j in jobs_of(mirror.pg, scene.visit)]
    assert len(queued) == len(set(queued)) == 2


def test_eko506_k03_an_update_left_behind_is_not_sent_when_the_customer_is_back(
    scene: Scene,
) -> None:
    """A's edit waits in the queue while the customer goes A to B to A: the old event's owner is
    the visit's again, and the update is still not sent for it."""
    mirror = scene.mirror
    edit(scene.rep_a, scene.visit, start=("2026-11-30", "12:00"), end=("2026-11-30", "13:00"))
    scene.reassign(REP_B)
    mirror.clock.advance(seconds=1)
    scene.reassign(REP_A)

    mirror.run()

    assert sorted((r.operation, r.grant) for r in mirror.calendar.writes()) == [
        ("delete", GRANT_A),
        ("insert", GRANT_A),
    ]
    assert set(mirror.calendar.live(GRANT_A)) == {scene.newest()["event_id"]}
    assert flag(scene.rep_a, scene.visit) is False


@pytest.mark.parametrize("moved", [True, False], ids=["moved", "contrast-not-moved"])
def test_eko506_k03_a_create_taken_away_while_running_flags_nothing(
    scene: Scene, moved: bool
) -> None:
    """A's first create is claimed and not yet sent when the reassignment removes it: its end says
    nothing about the new owner's visit. Contrast: with its job still there the end flags it."""
    mirror = scene.mirror
    visit = plan(
        scene.rep_a, scene.customer, start=("2026-12-02", "10:00"), end=("2026-12-02", "11:00")
    )
    store = mirror.jobs()._store
    job = store.claim(mirror.clock.now())
    assert job is not None and str(job.visit_id) == visit
    if moved:
        mirror.clock.advance(seconds=1)
        scene.reassign(REP_B)

    store.ended(job, mirror.clock.now())

    assert flag(scene.rep_b if moved else scene.rep_a, visit) is not moved
