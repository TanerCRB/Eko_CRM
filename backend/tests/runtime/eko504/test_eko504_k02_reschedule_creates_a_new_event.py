"""EKO-5-04 K-02 (VIS-11, VIS-10; ADR-0006-C16, the EKO-5-04 addendum's ADR-0006-C44; Q-A1 A,
Q-A2 A): the owner's reschedule decision on a visit Awaiting decision writes the new times, sets
Moved and leaves Awaiting decision; once the worker drains, the double has received exactly one
create for the visit, under an identifier the visit never had, and no request naming the deleted
event's identifier; the next poll leaves the visit Planned. Contrast: the VIS-10 reschedule of a
Planned visit with a live event updates that event and creates none.

Runtime, on real PostgreSQL 18, the OIDC stub and the Google test double; every value is synthetic.
"""

from datetime import UTC, datetime
from typing import Any

import pytest

from tests.runtime.eko301.conftest import MANAGER, REP_A, REP_B
from tests.runtime.eko502.conftest import (
    ENVIRONMENT,
    Mirror,
    archive,
    make_customer,
    read,
    records,
    reschedule,
)
from tests.runtime.eko503.conftest import ENVIRONMENT_KEY, mirrored, poll, state_of
from tests.runtime.eko504.conftest import (
    RESTORE_FIRST,
    after_the_end,
    answer,
    decide_reschedule,
    deleted_in_google,
    drain,
    linked,
    prompted_ids,
    requests_naming,
    stored,
    visit_values,
)

pytestmark = pytest.mark.runtime

GRANT = "rt-k02-504"
GRANT_B = "rt-k02-504-b"
NEW_START = datetime(2026, 12, 2, 8, 0, tzinfo=UTC)
NEW_END = datetime(2026, 12, 2, 9, 30, tzinfo=UTC)


def instant(value: str) -> datetime:
    return datetime.fromisoformat(value)


def private_of(insert: Any) -> dict[str, str]:
    found: dict[str, str] = insert.body["extendedProperties"]["private"]
    return found


def test_eko504_k02_reschedule_decision_creates_one_event_under_a_new_identifier(
    mirror: Mirror,
) -> None:
    rep = linked(mirror, REP_A, ["rep"], GRANT)
    visit_id, old_id = deleted_in_google(mirror, rep, GRANT)
    [deleted_before] = records(mirror.pg, visit_id)

    response = decide_reschedule(rep, visit_id)

    assert response.status_code == 200, response.text[:300]
    shown = response.json()
    assert (shown["id"], shown["state"], shown["moved"]) == (visit_id, "planned", True)
    assert (instant(shown["starts_at"]), instant(shown["ends_at"])) == (NEW_START, NEW_END)
    again = read(rep, visit_id)
    assert (again["state"], again["moved"]) == ("planned", True)
    assert (instant(again["starts_at"]), instant(again["ends_at"])) == (NEW_START, NEW_END)
    assert visit_values(mirror.pg, visit_id)["awaiting_decision"] is False

    drain(mirror)

    [insert] = mirror.calendar.all("insert")
    assert [r.operation for r in mirror.calendar.writes()] == ["insert"]
    new_id = insert.body["id"]
    assert new_id != old_id
    assert f"{ENVIRONMENT}:{visit_id}" in private_of(insert).values()
    assert private_of(insert).get(ENVIRONMENT_KEY) == ENVIRONMENT
    assert instant(insert.body["start"]["dateTime"]) == NEW_START
    assert instant(insert.body["end"]["dateTime"]) == NEW_END
    assert insert.params.get("sendUpdates") == ["none"]
    assert "attendees" not in insert.body
    assert requests_naming(mirror.calendar, old_id) == []
    deleted_after, created = records(mirror.pg, visit_id)
    assert deleted_after == deleted_before
    assert (created["event_id"], created["state"]) == (new_id, "confirmed")
    assert created["owner_subject"] == REP_A
    assert new_id in mirror.calendar.live(GRANT)

    mirror.clock.advance(minutes=2)
    poll(mirror)

    assert state_of(rep, visit_id) == "planned"
    assert visit_values(mirror.pg, visit_id)["awaiting_decision"] is False
    assert prompted_ids(rep) == []


def test_eko504_k02_contrast_the_vis10_reschedule_of_a_live_event_updates_it(
    mirror: Mirror,
) -> None:
    rep = linked(mirror, REP_A, ["rep"], GRANT)
    visit_id, event_id = mirrored(mirror, rep)
    mirror.calendar.forget()

    reschedule(rep, visit_id, ("2026-12-02", "09:00"), ("2026-12-02", "10:30"))
    drain(mirror)

    assert mirror.calendar.all("insert") == []
    patches = [r for r in mirror.calendar.writes() if r.operation in ("patch", "put")]
    assert len(patches) == 1 and patches[0].path.endswith(f"/{event_id}")
    assert len(records(mirror.pg, visit_id)) == 1


def test_eko504_k02_times_equal_to_the_deleted_events_still_move_and_create(
    mirror: Mirror,
) -> None:
    rep = linked(mirror, REP_A, ["rep"], GRANT)
    visit_id, old_id = deleted_in_google(mirror, rep, GRANT)

    response = decide_reschedule(rep, visit_id, ("2026-11-30", "10:00"), ("2026-11-30", "11:00"))
    drain(mirror)

    assert response.status_code == 200, response.text[:300]
    assert (response.json()["state"], response.json()["moved"]) == ("planned", True)
    [insert] = mirror.calendar.all("insert")
    assert insert.body["id"] != old_id


def test_eko504_k02_a_visit_moved_before_the_deletion_stays_moved(mirror: Mirror) -> None:
    rep = linked(mirror, REP_A, ["rep"], GRANT)
    visit_id, event_id = mirrored(mirror, rep)
    reschedule(rep, visit_id, ("2026-11-30", "12:00"), ("2026-11-30", "13:00"))
    drain(mirror)
    assert read(rep, visit_id)["moved"] is True
    mirror.clock.advance(minutes=2)
    mirror.calendar.remove(GRANT, event_id)
    poll(mirror)
    assert state_of(rep, visit_id) == "awaiting_decision"

    response = decide_reschedule(rep, visit_id)

    assert response.status_code == 200, response.text[:300]
    assert response.json()["moved"] is True
    assert visit_values(mirror.pg, visit_id)["moved"] is True


def test_eko504_k02_accepted_after_the_original_end(mirror: Mirror) -> None:
    rep = linked(mirror, REP_A, ["rep"], GRANT)
    visit_id, old_id = deleted_in_google(mirror, rep, GRANT)
    rep = after_the_end(mirror, REP_A, ["rep"])

    response = decide_reschedule(rep, visit_id)
    drain(mirror)

    assert response.status_code == 200, response.text[:300]
    assert response.json()["state"] == "planned"
    [insert] = mirror.calendar.all("insert")
    assert insert.body["id"] != old_id


def test_eko504_k02_new_times_in_the_past_are_accepted(mirror: Mirror) -> None:
    """G-5 A: as the VIS-10 reschedule's are; judged on the injected clock, the visit is Held."""
    rep = linked(mirror, REP_A, ["rep"], GRANT)
    visit_id, _ = deleted_in_google(mirror, rep, GRANT)

    response = decide_reschedule(rep, visit_id, ("2026-11-02", "09:00"), ("2026-11-02", "10:00"))

    assert response.status_code == 200, response.text[:300]
    assert (response.json()["state"], response.json()["moved"]) == ("held", True)
    assert visit_values(mirror.pg, visit_id)["awaiting_decision"] is False


BAD_BODIES: dict[str, dict[str, Any]] = {
    "end-not-after-start": {
        "json": {
            "start": {"date": "2026-12-02", "time": "10:00"},
            "end": {"date": "2026-12-02", "time": "10:00"},
        }
    },
    "time-with-offset": {
        "json": {
            "start": {"date": "2026-12-02", "time": "10:00+01:00"},
            "end": {"date": "2026-12-02", "time": "11:00"},
        }
    },
    "missing-body": {"json": None},
    "unknown-field": {
        "json": {
            "start": {"date": "2026-12-02", "time": "10:00"},
            "end": {"date": "2026-12-02", "time": "11:00"},
            "owner": REP_B,
        }
    },
}


@pytest.mark.parametrize("case", sorted(BAD_BODIES))
def test_eko504_k02_a_refused_body_is_422_and_changes_nothing(mirror: Mirror, case: str) -> None:
    rep = linked(mirror, REP_A, ["rep"], GRANT)
    visit_id, _ = deleted_in_google(mirror, rep, GRANT)
    before = stored(mirror.pg, visit_id)

    response = decide_reschedule(rep, visit_id, **BAD_BODIES[case])
    drain(mirror)

    assert response.status_code == 422, response.text[:300]
    assert stored(mirror.pg, visit_id) == before
    assert mirror.calendar.writes() == []


def test_eko504_k02_without_a_working_link_accepted_flagged_and_nothing_sent(
    mirror: Mirror,
) -> None:
    rep = linked(mirror, REP_A, ["rep"], GRANT)
    visit_id, _ = deleted_in_google(mirror, rep, GRANT)
    unlinked = rep.send("DELETE", "/api/calendar-link")
    assert unlinked.status_code in (200, 204), unlinked.text[:300]
    mirror.calendar.forget()

    response = decide_reschedule(rep, visit_id)
    drain(mirror)

    assert response.status_code == 200, response.text[:300]
    assert response.json()["state"] == "planned"
    assert mirror.calendar.all() == []
    assert read(rep, visit_id)["unsynchronised"] is True
    assert len(records(mirror.pg, visit_id)) == 2


def test_eko504_k02_an_archived_customer_is_refused_restore_it_first(mirror: Mirror) -> None:
    rep = linked(mirror, REP_A, ["rep"], GRANT)
    customer_id = make_customer(rep)
    visit_id, _ = deleted_in_google(mirror, rep, GRANT, customer_id)
    # Past the visit's end, so the archive does not cancel it (ADR-0003-C51).
    rep = after_the_end(mirror, REP_A, ["rep"])
    archive(rep, customer_id)
    before = stored(mirror.pg, visit_id)

    response = decide_reschedule(rep, visit_id)
    drain(mirror)

    assert answer(response) == RESTORE_FIRST
    assert stored(mirror.pg, visit_id) == before
    assert state_of(rep, visit_id) == "awaiting_decision"
    assert mirror.calendar.writes() == []


def test_eko504_c44_a_reassigned_visits_create_reaches_the_new_owners_calendar(
    mirror: Mirror,
) -> None:
    """The EKO-5-04 addendum, ADR-0006-C44, as EKO-5-06 ends its transfer-mark stop: the new
    owner's reschedule decision creates the event in the new owner's calendar, and only there."""
    rep_a = linked(mirror, REP_A, ["rep"], GRANT)
    rep_b = linked(mirror, REP_B, ["rep"], GRANT_B)
    customer_id = make_customer(rep_a)
    visit_id, _ = deleted_in_google(mirror, rep_a, GRANT, customer_id)
    manager = mirror.login(MANAGER, ["manager"])
    moved = manager.send(
        "POST", "/api/customers/reassign", json={"customer_ids": [customer_id], "target": REP_B}
    )
    assert moved.status_code == 204, moved.text[:300]
    assert prompted_ids(rep_b) == [visit_id]
    mirror.calendar.forget()

    response = decide_reschedule(rep_b, visit_id)
    drain(mirror)

    assert response.status_code == 200, response.text[:300]
    assert [(r.operation, r.grant) for r in mirror.calendar.writes()] == [("insert", GRANT_B)]
    assert read(rep_b, visit_id)["unsynchronised"] is False
