"""EKO-5-06 K-01 (CUS-10; ADR-0006 *Reassignment (CUS-10)*, *A new create uses a new identifier*;
ADR-0006-C16, reassignment clause): after a reassignment the event of each future visit is deleted
from the previous owner's calendar and created in the new owner's under a new identifier; the
visit counts neither as Moved nor as Cancelled; from then on only the new event is the visit's.

Runtime, on real PostgreSQL 18, the OIDC stub and the Google test double; values are synthetic.
"""

import pytest

from tests.runtime.eko301.conftest import MANAGER, REP_A, REP_B
from tests.runtime.eko502.conftest import (
    Mirror,
    cancel,
    edit,
    flag,
    jobs_of,
    make_customer,
    plan,
    read,
    records,
)
from tests.runtime.eko503.conftest import poll, state_of, wall
from tests.runtime.eko504.conftest import decide_reschedule, deleted_in_google, prompted_ids
from tests.runtime.eko506.conftest import GRANT_A, GRANT_B, Scene, mark_count

pytestmark = pytest.mark.runtime


def test_eko506_k01_the_event_leaves_as_calendar_and_appears_in_bs(scene: Scene) -> None:
    mirror = scene.mirror
    before = mirror.calendar.of(GRANT_A)[scene.first_event].body
    scene.reassign(REP_B)
    assert mirror.calendar.all() == [], "the request itself called Google"
    mirror.run()

    assert mirror.calendar.live(GRANT_A) == {}
    [(event_id, event)] = mirror.calendar.live(GRANT_B).items()
    assert event_id != scene.first_event
    assert {k: v for k, v in event.body.items() if k != "id"} == {
        k: v for k, v in before.items() if k != "id"
    }
    sent = sorted((r.operation, r.grant) for r in mirror.calendar.writes())
    assert sent == [("delete", GRANT_A), ("insert", GRANT_B)]
    shown = read(scene.rep_b, scene.visit)
    assert (shown["state"], shown["moved"], shown["unsynchronised"]) == ("planned", False, False)
    assert mark_count(mirror) == 0
    assert jobs_of(mirror.pg, scene.visit) == []


def test_eko506_k01_contrast_without_a_reassignment_nothing_moves(scene: Scene) -> None:
    scene.mirror.run()
    assert set(scene.mirror.calendar.live(GRANT_A)) == {scene.first_event}
    assert scene.mirror.calendar.live(GRANT_B) == {}
    assert scene.mirror.calendar.writes() == []


def test_eko506_k01_a_visit_that_stays_keeps_its_event(scene: Scene) -> None:
    """A cancelled and an ended visit, and another customer's visit, are not moved."""
    mirror = scene.mirror
    ended = plan(
        scene.rep_a, scene.customer, start=("2026-11-12", "10:00"), end=("2026-11-12", "11:00")
    )
    cancelled = plan(
        scene.rep_a, scene.customer, start=("2026-12-03", "10:00"), end=("2026-12-03", "11:00")
    )
    mirror.run()
    cancel(scene.rep_a, cancelled)
    mirror.run()
    mirror.clock.advance(hours=3)
    # The earlier sessions may have expired with the clock: the manager signs in again.
    scene.manager = mirror.login(MANAGER, ["manager"])
    scene.reassign(REP_B)
    mirror.run()
    assert len(records(mirror.pg, ended)) == len(records(mirror.pg, cancelled)) == 1
    [kept] = records(mirror.pg, ended)
    assert set(mirror.calendar.live(GRANT_A)) == {kept["event_id"]}
    assert len(mirror.calendar.live(GRANT_B)) == 1


def test_eko506_k01_back_to_a_gives_a_third_identifier(scene: Scene) -> None:
    mirror = scene.mirror
    scene.reassign(REP_B)
    mirror.run()
    mirror.clock.advance(seconds=1)
    scene.reassign(REP_A)
    mirror.run()
    identifiers = [r["event_id"] for r in records(mirror.pg, scene.visit)]
    assert len(set(identifiers)) == 3
    assert set(mirror.calendar.live(GRANT_A)) == {identifiers[2]}
    assert mirror.calendar.live(GRANT_B) == {}
    assert flag(scene.rep_a, scene.visit) is False


def test_eko506_k01_back_to_a_before_any_pass_leaves_one_event(scene: Scene) -> None:
    """A to B to A with the worker stopped: B's create was never sent, so B's calendar is never
    written, and A's calendar ends with the new event alone."""
    mirror = scene.mirror
    scene.reassign(REP_B)
    mirror.clock.advance(seconds=1)
    scene.reassign(REP_A)
    mirror.run()
    assert set(mirror.calendar.live(GRANT_A)) == {scene.newest()["event_id"]}
    assert scene.newest()["event_id"] != scene.first_event
    assert all(r.grant == GRANT_A for r in mirror.calendar.writes())
    assert flag(scene.rep_a, scene.visit) is False


def test_eko506_k01_later_changes_reach_only_the_new_event(scene: Scene) -> None:
    mirror = scene.mirror
    mirror.calendar.modes["delete"] = "server_error"
    scene.reassign(REP_B)
    mirror.run()
    # Still confirmed: a refused deletion would put it out of reach of an update by itself.
    assert scene.record_of(scene.first_event)["state"] == "confirmed"
    old = mirror.calendar.of(GRANT_A)[scene.first_event]
    assert old.live
    unchanged = (old.etag, dict(old.body))
    new_id = scene.newest()["event_id"]
    mirror.calendar.forget()

    edit(scene.rep_b, scene.visit, start=("2026-11-30", "12:00"), end=("2026-11-30", "13:00"))
    mirror.run()
    assert [(r.operation, r.grant) for r in mirror.calendar.writes()] == [("patch", GRANT_B)]
    assert (old.etag, old.body) == unchanged

    mirror.calendar.modes["delete"] = "accept"
    cancel(scene.rep_b, scene.visit)
    mirror.run()
    assert not mirror.calendar.of(GRANT_B)[new_id].live


@pytest.mark.parametrize("target", [REP_B, REP_A], ids=["a-b", "a-b-a"])
def test_eko506_k01_a_change_in_the_old_event_counts_nowhere(scene: Scene, target: str) -> None:
    """The old event, still in A's calendar because its deletion fails, is changed and then
    removed there: the visit keeps its times and its state, also when A owns it again."""
    mirror = scene.mirror
    mirror.calendar.modes["delete"] = "server_error"
    scene.reassign(REP_B)
    if target == REP_A:
        mirror.clock.advance(seconds=1)
        scene.reassign(REP_A)
    mirror.run()
    assert scene.record_of(scene.first_event)["state"] == "confirmed"
    owner = scene.rep_b if target == REP_B else scene.rep_a
    before = read(owner, scene.visit)
    mirror.clock.advance(minutes=2)
    mirror.calendar.edit(
        GRANT_A,
        scene.first_event,
        at=mirror.clock.now(),
        start=wall("2026-12-05T09:00:00+01:00"),
        end=wall("2026-12-05T10:00:00+01:00"),
    )
    listed = len(mirror.calendar.lists())
    poll(mirror)
    assert len(mirror.calendar.lists()) > listed, "no calendar was polled"
    assert read(owner, scene.visit) == before
    mirror.calendar.remove(GRANT_A, scene.first_event)
    mirror.clock.advance(minutes=3)
    poll(mirror)
    assert state_of(owner, scene.visit) == "planned"


def test_eko506_k01_contrast_a_change_in_the_new_event_is_taken(scene: Scene) -> None:
    mirror = scene.mirror
    scene.reassign(REP_B)
    mirror.run()
    mirror.clock.advance(minutes=2)
    mirror.calendar.edit(
        GRANT_B,
        scene.newest()["event_id"],
        at=mirror.clock.now(),
        start=wall("2026-12-05T09:00:00+01:00"),
        end=wall("2026-12-05T10:00:00+01:00"),
    )
    poll(mirror)
    assert read(scene.rep_b, scene.visit)["moved"] is True


def test_eko506_k01_an_awaiting_decision_visit_gets_an_event_only_once_decided(
    mirror: Mirror, scene: Scene
) -> None:
    visit, _ = deleted_in_google(
        mirror, scene.rep_a, GRANT_A, scene.customer,
        start=("2026-12-01", "10:00"), end=("2026-12-01", "11:00"),
    )  # fmt: skip
    scene.reassign(REP_B)
    mirror.run()
    assert len(records(mirror.pg, visit)) == 1
    assert prompted_ids(scene.rep_b) == [visit]
    moved_event = scene.newest()["event_id"]
    assert set(mirror.calendar.live(GRANT_B)) == {moved_event}

    assert decide_reschedule(scene.rep_b, visit).status_code == 200
    mirror.run()
    assert len(mirror.calendar.live(GRANT_B)) == 2


def test_eko506_k01_many_visits_of_several_customers_move_in_one_request(scene: Scene) -> None:
    mirror = scene.mirror
    customers = [scene.customer] + [
        make_customer(scene.rep_a, f"Gospodarstwo {n}", contacts=[]) for n in range(4)
    ]
    for customer in customers:
        for hour in ("08", "12", "14"):
            plan(
                scene.rep_a, customer,
                start=("2026-12-04", f"{hour}:00"), end=("2026-12-04", f"{hour}:30"),
            )  # fmt: skip
    mirror.run()
    count = len(mirror.calendar.live(GRANT_A))
    assert count == 16
    response = scene.manager.send(
        "POST", "/api/customers/reassign", json={"customer_ids": customers, "target": REP_B}
    )
    assert response.status_code == 204, response.text[:300]
    mirror.run()
    assert mirror.calendar.live(GRANT_A) == {}
    assert len(mirror.calendar.live(GRANT_B)) == count
