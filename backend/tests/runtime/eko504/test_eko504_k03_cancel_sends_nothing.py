"""EKO-5-04 K-03 (VIS-11; the EKO-5-04 addendum, Q-A6 A): the owner's cancel decision on a visit
Awaiting decision makes it Cancelled with Moved as it was, and once the worker drains the double
has received no request for it, neither a deletion nor a create. Contrast: the VIS-10 cancel of a
Planned visit with a live event sends exactly one deletion of its identifier.

Runtime, on real PostgreSQL 18, the OIDC stub and the Google test double; every value is synthetic.
"""

from typing import Any

import pytest

from tests.runtime.eko301.conftest import REP_A, REP_B
from tests.runtime.eko502.conftest import (
    Mirror,
    archive,
    cancel,
    jobs_of,
    make_customer,
    read,
    records,
    reschedule,
)
from tests.runtime.eko503.conftest import mirrored, poll, state_of
from tests.runtime.eko504.conftest import (
    after_the_end,
    decide_cancel,
    deleted_in_google,
    drain,
    linked,
    prompted_ids,
    times_body,
    visit_values,
)

pytestmark = pytest.mark.runtime

GRANT = "rt-k03-504"

BODIES: dict[str, dict[str, Any]] = {
    "times": times_body(("2026-12-02", "09:00"), ("2026-12-02", "10:30")),
    "state": {"moved": True, "cancelled": False, "state": "planned", "owner_subject": REP_B},
    "reschedule-fields": {
        "start": {"date": "2026-12-02", "time": "09:00"},
        "end": {"date": "2026-12-02", "time": "10:30"},
        "note": "x",
    },
}


@pytest.mark.parametrize("moved", [False, True], ids=["not-moved", "moved"])
def test_eko504_k03_cancel_decision_cancels_keeps_moved_and_sends_nothing(
    mirror: Mirror, moved: bool
) -> None:
    rep = linked(mirror, REP_A, ["rep"], GRANT)
    visit_id, event_id = mirrored(mirror, rep)
    if moved:
        reschedule(rep, visit_id, ("2026-11-30", "12:00"), ("2026-11-30", "13:00"))
        drain(mirror)
        mirror.clock.advance(minutes=2)
    mirror.calendar.remove(GRANT, event_id)
    poll(mirror)
    assert state_of(rep, visit_id) == "awaiting_decision"
    [deleted_before] = records(mirror.pg, visit_id)
    mirror.calendar.forget()

    response = decide_cancel(rep, visit_id)

    assert response.status_code == 200, response.text[:300]
    assert (response.json()["state"], response.json()["moved"]) == ("cancelled", moved)
    assert (read(rep, visit_id)["state"], read(rep, visit_id)["moved"]) == ("cancelled", moved)
    assert visit_values(mirror.pg, visit_id)["moved"] is moved

    drain(mirror)

    assert mirror.calendar.all() == []
    assert jobs_of(mirror.pg, visit_id) == []
    assert records(mirror.pg, visit_id) == [deleted_before]
    assert (read(rep, visit_id)["state"], read(rep, visit_id)["moved"]) == ("cancelled", moved)
    assert prompted_ids(rep) == []


def test_eko504_k03_contrast_the_vis10_cancel_of_a_live_event_deletes_it(mirror: Mirror) -> None:
    rep = linked(mirror, REP_A, ["rep"], GRANT)
    visit_id, event_id = mirrored(mirror, rep)
    mirror.calendar.forget()

    cancel(rep, visit_id)
    drain(mirror)

    [deletion] = mirror.calendar.writes()
    assert deletion.operation == "delete" and deletion.path.endswith(f"/{event_id}")


def test_eko504_k03_accepted_after_the_original_end(mirror: Mirror) -> None:
    rep = linked(mirror, REP_A, ["rep"], GRANT)
    visit_id, _ = deleted_in_google(mirror, rep, GRANT)
    rep = after_the_end(mirror, REP_A, ["rep"])

    response = decide_cancel(rep, visit_id)
    drain(mirror)

    assert response.status_code == 200, response.text[:300]
    assert response.json()["state"] == "cancelled"
    assert mirror.calendar.all() == []


def test_eko504_k03_accepted_for_an_archived_customer(mirror: Mirror) -> None:
    rep = linked(mirror, REP_A, ["rep"], GRANT)
    customer_id = make_customer(rep)
    visit_id, _ = deleted_in_google(mirror, rep, GRANT, customer_id)
    rep = after_the_end(mirror, REP_A, ["rep"])
    archive(rep, customer_id)
    mirror.calendar.forget()

    response = decide_cancel(rep, visit_id)
    drain(mirror)

    assert response.status_code == 200, response.text[:300]
    assert response.json()["state"] == "cancelled"
    assert mirror.calendar.all() == []


def test_eko504_k03_without_a_working_link_accepted_nothing_queued_or_sent(
    mirror: Mirror,
) -> None:
    rep = linked(mirror, REP_A, ["rep"], GRANT)
    visit_id, _ = deleted_in_google(mirror, rep, GRANT)
    unlinked = rep.send("DELETE", "/api/calendar-link")
    assert unlinked.status_code in (200, 204), unlinked.text[:300]
    mirror.calendar.forget()

    response = decide_cancel(rep, visit_id)

    assert response.status_code == 200, response.text[:300]
    assert jobs_of(mirror.pg, visit_id) == []
    drain(mirror)
    assert mirror.calendar.all() == []


@pytest.mark.parametrize("body", list(BODIES), ids=list(BODIES))
def test_eko504_a02_a_body_sent_with_the_cancel_decision_is_ignored(
    mirror: Mirror, body: str
) -> None:
    """A-02 (Issue #394): the cancel decision declares no body, so whatever one carries (times, a
    Moved, state or owner value, reschedule fields) changes nothing: the visit is Cancelled with
    Moved as it was, every other stored value of the visit is as before, nothing is sent and no
    job or record changes."""
    rep = linked(mirror, REP_A, ["rep"], GRANT)
    visit_id, event_id = mirrored(mirror, rep)
    mirror.calendar.remove(GRANT, event_id)
    poll(mirror)
    assert state_of(rep, visit_id) == "awaiting_decision"
    [deleted_before] = records(mirror.pg, visit_id)
    mirror.calendar.forget()
    before = visit_values(mirror.pg, visit_id)
    jobs_before = jobs_of(mirror.pg, visit_id)

    response = decide_cancel(rep, visit_id, json=BODIES[body])

    assert response.status_code == 200, response.text[:300]
    assert (response.json()["state"], response.json()["moved"]) == ("cancelled", False)
    after = visit_values(mirror.pg, visit_id)
    assert after == {**before, "cancelled": True}
    drain(mirror)
    assert mirror.calendar.all() == []
    assert jobs_of(mirror.pg, visit_id) == jobs_before
    assert records(mirror.pg, visit_id) == [deleted_before]
