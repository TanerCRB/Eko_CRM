"""EKO-5-06 K-02 (CUS-10, VIS-7, VIS-8; ADR-0006 *Retry*, *Lost access*, *Removals not carried
out*; gate 1, decision 1 A): the deletion and the create wait each on its own owner's calendar, and
the visit stays Unsynchronised until both are carried out.

Runtime, on real PostgreSQL 18, the OIDC stub and the Google test double; values are synthetic.
"""

import threading
from datetime import timedelta

import pytest

from app.data.calendar_events import _done
from tests.runtime.eko301.conftest import MANAGER, REP_A, REP_B
from tests.runtime.eko501.conftest import unlink
from tests.runtime.eko502.conftest import Mirror, edit, flag, jobs_of, make_customer, plan, records
from tests.runtime.eko504.conftest import linked
from tests.runtime.eko506.conftest import GRANT_A, GRANT_B, REASSIGN, Scene, scene_of

pytestmark = pytest.mark.runtime


def test_eko506_k02_b_without_a_calendar_as_event_goes_and_bs_waits_for_the_link(
    mirror: Mirror,
) -> None:
    scene = scene_of(mirror, b_linked=False)
    scene.reassign(REP_B)
    mirror.run()
    assert mirror.calendar.live(GRANT_A) == {}
    assert flag(scene.rep_b, scene.visit) is True

    mirror.link(scene.rep_b, GRANT_B)
    mirror.run()
    assert set(mirror.calendar.live(GRANT_B)) == {scene.newest()["event_id"]}
    assert flag(scene.rep_b, scene.visit) is False


def test_eko506_k02_a_unlinked_bs_event_is_created_and_the_old_one_stays_due(
    scene: Scene,
) -> None:
    mirror = scene.mirror
    assert unlink(scene.rep_a).status_code < 300
    scene.reassign(REP_B)
    mirror.run()
    assert set(mirror.calendar.live(GRANT_A)) == {scene.first_event}
    assert len(mirror.calendar.live(GRANT_B)) == 1
    assert [job["kind"] for job in jobs_of(mirror.pg, scene.visit)] == ["delete_event"]
    assert flag(scene.rep_b, scene.visit) is True


@pytest.mark.parametrize("failure", ["server_error", "forbidden"])
def test_eko506_k02_a_deletion_that_fails_is_retried_and_then_clears_the_flag(
    scene: Scene, failure: str
) -> None:
    mirror = scene.mirror
    mirror.calendar.modes["delete"] = failure
    scene.reassign(REP_B)
    mirror.run()
    assert len(mirror.calendar.live(GRANT_B)) == 1
    assert flag(scene.rep_b, scene.visit) is True

    mirror.calendar.modes["delete"] = "accept"
    mirror.clock.advance(hours=24, minutes=1)
    mirror.run()
    assert mirror.calendar.live(GRANT_A) == {}
    assert flag(mirror.login(REP_B, ["rep"]), scene.visit) is False


def test_eko506_k02_a_create_that_fails_is_retried_and_the_old_event_is_gone(
    scene: Scene,
) -> None:
    mirror = scene.mirror
    mirror.calendar.modes["insert"] = "server_error"
    scene.reassign(REP_B)
    mirror.run()
    assert mirror.calendar.live(GRANT_A) == mirror.calendar.live(GRANT_B) == {}
    assert flag(scene.rep_b, scene.visit) is True

    mirror.calendar.modes["insert"] = "accept"
    mirror.clock.advance(minutes=2)
    mirror.run()
    assert set(mirror.calendar.live(GRANT_B)) == {scene.newest()["event_id"]}
    assert flag(scene.rep_b, scene.visit) is False


def test_eko506_k02_a_visit_never_sent_for_a_leaves_nothing_due_for_a(mirror: Mirror) -> None:
    """A never linked a calendar: there is nothing to delete, so the visit does not stay
    Unsynchronised for a calendar that never held its event."""
    rep_a = mirror.login(REP_A, ["rep"])
    rep_b = linked(mirror, REP_B, ["rep"], GRANT_B)
    manager = mirror.login(MANAGER, ["manager"])
    customer = make_customer(rep_a)
    visit = plan(rep_a, customer)
    mirror.run()
    mirror.clock.advance(seconds=1)
    moved = manager.send("POST", REASSIGN, json={"customer_ids": [customer], "target": REP_B})
    assert moved.status_code == 204, moved.text[:300]
    mirror.run()
    assert [r["state"] for r in records(mirror.pg, visit)] == ["deleted", "confirmed"]
    assert jobs_of(mirror.pg, visit) == []
    assert flag(rep_b, visit) is False


def test_eko506_k02_a_create_sent_and_unanswered_for_a_is_still_removed(mirror: Mirror) -> None:
    """A's create reached the calendar and its answer was lost; the reassignment comes before the
    retry. The event is deleted from A's calendar and no second one is made there."""
    rep_a = linked(mirror, REP_A, ["rep"], GRANT_A)
    rep_b = linked(mirror, REP_B, ["rep"], GRANT_B)
    manager = mirror.login(MANAGER, ["manager"])
    customer = make_customer(rep_a)
    mirror.calendar.script["insert"] = ["store_and_drop"]
    visit = plan(rep_a, customer)
    mirror.run()
    assert len(mirror.calendar.live(GRANT_A)) == 1
    mirror.clock.advance(seconds=1)
    moved = manager.send("POST", REASSIGN, json={"customer_ids": [customer], "target": REP_B})
    assert moved.status_code == 204, moved.text[:300]
    for _ in range(3):
        mirror.clock.advance(minutes=2)
        mirror.run()
    assert mirror.calendar.live(GRANT_A) == {}
    assert len(mirror.calendar.live(GRANT_B)) == 1
    assert jobs_of(mirror.pg, visit) == []
    assert flag(rep_b, visit) is False


@pytest.mark.parametrize("refused", ["insert", "patch"])
def test_eko506_k02_a_late_deletion_does_not_hide_a_refused_write_of_the_new_event(
    scene: Scene, refused: str
) -> None:
    """Google refuses the new event's create, or an edit of it, for good; the old event's deletion
    succeeds only later. The visit stays Unsynchronised."""
    mirror = scene.mirror
    mirror.calendar.modes["delete"] = "server_error"
    mirror.calendar.modes[refused] = "forbidden"
    scene.reassign(REP_B)
    mirror.run()
    if refused == "patch":
        edit(scene.rep_b, scene.visit, start=("2026-11-30", "12:00"), end=("2026-11-30", "13:00"))
        mirror.run()
    assert [job["kind"] for job in jobs_of(mirror.pg, scene.visit)] == ["delete_event"]
    mirror.calendar.modes["delete"] = "accept"
    mirror.clock.advance(minutes=20)
    mirror.run()
    assert mirror.calendar.live(GRANT_A) == {}
    assert jobs_of(mirror.pg, scene.visit) == []
    assert flag(scene.rep_b, scene.visit) is True


def test_eko506_k02_both_halves_ending_at_once_clear_the_flag(scene: Scene) -> None:
    """The deletion and the create are confirmed in two transactions, neither seeing the other's:
    the later one still finds nothing left and clears the flag."""
    mirror = scene.mirror
    scene.reassign(REP_B)
    now = mirror.clock.now()
    store = mirror.jobs()._store
    jobs = [job for job in (store.claim(now), store.claim(now)) if job is not None]
    assert {job.owner_subject for job in jobs} == {REP_A, REP_B}
    for job in jobs:
        store.retry(job, 1, now)
    assert flag(scene.rep_b, scene.visit) is True
    removal, create = sorted(jobs, key=lambda job: job.owner_subject != REP_A)
    with store._connection() as first:
        _done(first, removal, now)
        second = threading.Thread(
            target=store.written, args=(create, now, now + timedelta(hours=1), now, now)
        )
        second.start()
        second.join(2)
        first.commit()
    second.join(20)
    assert not second.is_alive()
    assert jobs_of(mirror.pg, scene.visit) == []
    assert flag(scene.rep_b, scene.visit) is False
