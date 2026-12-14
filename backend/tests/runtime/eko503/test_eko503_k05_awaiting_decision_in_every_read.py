"""EKO-5-03 K-05, backend half (C-3 A, C-4 A, C-5 A; Q-9 A): every read that reports a visit's
state reports Awaiting decision, after the end too; an edit of such a visit is accepted, stays on
the visit, keeps the state and sends nothing; a cancel makes it Cancelled. The SPA half (the badge,
no action, no screen broken) is the frontend's.

Runtime, on real PostgreSQL 18, the OIDC stub and the Google test double; every value is synthetic.
"""

from datetime import datetime, timedelta
from typing import Any

import pytest

from tests.runtime.eko301.conftest import MANAGER, REP_A, REP_B
from tests.runtime.eko502.conftest import Mirror, cancel, edit, jobs_of
from tests.runtime.eko503.conftest import mirrored, poll, state_of, visit_values

pytestmark = pytest.mark.runtime

GRANT = "rt-k05-503"
VISITS = "/api/visits"
AWAITING = "awaiting_decision"


def deleted_in_google(mirror: Mirror) -> tuple[Any, str]:
    rep = mirror.login(REP_A, ["rep"])
    mirror.link(rep, GRANT)
    visit_id, event_id = mirrored(mirror, rep)
    mirror.calendar.remove(GRANT, event_id)
    poll(mirror)
    return rep, visit_id


def states_in_every_read(browser: Any, visit_id: str) -> dict[str, str]:
    """The visit's state in the detail, the whole list and the period list of its day."""
    found = {"detail": state_of(browser, visit_id)}
    for name, path in (
        ("list", VISITS),
        ("period", f"{VISITS}/period?first=2026-11-30&last=2026-11-30"),
    ):
        response = browser.send("GET", path)
        assert response.status_code == 200, response.text[:300]
        [item] = [v for v in response.json()["items"] if v["id"] == visit_id]
        found[name] = item["state"]
    return found


def visit_end(mirror: Mirror, visit_id: str) -> datetime:
    [row] = mirror.pg.rows("SELECT ends_at FROM visit WHERE id = %s", (visit_id,))
    ends: datetime = row[0]
    return ends


def test_eko503_k05_every_read_reports_awaiting_decision_to_owner_and_manager(
    mirror: Mirror,
) -> None:
    rep, visit_id = deleted_in_google(mirror)
    manager = mirror.login(MANAGER, ["manager"])

    assert set(states_in_every_read(rep, visit_id).values()) == {AWAITING}
    assert set(states_in_every_read(manager, visit_id).values()) == {AWAITING}


def test_eko503_k05_after_its_end_the_visit_still_reports_awaiting_decision(
    mirror: Mirror,
) -> None:
    rep, visit_id = deleted_in_google(mirror)
    mirror.clock.at = visit_end(mirror, visit_id) + timedelta(hours=1)
    rep = mirror.login(REP_A, ["rep"])  # the earlier session expired

    assert set(states_in_every_read(rep, visit_id).values()) == {AWAITING}


def test_eko503_k05_contrast_not_deleted_in_google_reads_planned_then_held(
    mirror: Mirror,
) -> None:
    rep = mirror.login(REP_A, ["rep"])
    mirror.link(rep, GRANT)
    visit_id, _ = mirrored(mirror, rep)
    poll(mirror)
    assert set(states_in_every_read(rep, visit_id).values()) == {"planned"}
    mirror.clock.at = visit_end(mirror, visit_id) + timedelta(hours=1)
    rep = mirror.login(REP_A, ["rep"])  # the earlier session expired
    assert set(states_in_every_read(rep, visit_id).values()) == {"held"}


@pytest.mark.parametrize("when", ["before-the-end", "after-the-end"])
def test_eko503_k05_an_edit_stays_on_the_visit_keeps_the_state_and_sends_nothing(
    mirror: Mirror, when: str
) -> None:
    rep, visit_id = deleted_in_google(mirror)
    if when == "after-the-end":
        mirror.clock.at = visit_end(mirror, visit_id) + timedelta(hours=1)
        rep = mirror.login(REP_A, ["rep"])  # the earlier session expired
    mirror.calendar.forget()

    answer = edit(rep, visit_id, start=("2026-12-01", "12:00"), end=("2026-12-01", "13:00"))
    mirror.run()
    poll(mirror)

    shown = answer.json()
    assert (shown["state"], shown["moved"]) == (AWAITING, True)
    assert shown["starts_at"] == "2026-12-01T11:00:00Z"
    assert state_of(rep, visit_id) == AWAITING
    assert visit_values(mirror, visit_id)["awaiting_decision"] is True
    assert jobs_of(mirror.pg, visit_id) == []
    assert [r for r in mirror.calendar.all() if r.operation != "list"] == []


def test_eko503_k05_contrast_the_same_edit_of_a_planned_visit_sends_one_update(
    mirror: Mirror,
) -> None:
    rep = mirror.login(REP_A, ["rep"])
    mirror.link(rep, GRANT)
    visit_id, _ = mirrored(mirror, rep)
    mirror.calendar.forget()

    edit(rep, visit_id, start=("2026-12-01", "12:00"), end=("2026-12-01", "13:00"))
    mirror.run()

    assert [r.operation for r in mirror.calendar.writes()] == ["patch"]


def test_eko503_k05_a_cancel_makes_it_cancelled_and_sends_nothing(mirror: Mirror) -> None:
    rep, visit_id = deleted_in_google(mirror)
    mirror.calendar.forget()

    answered = cancel(rep, visit_id).json()["state"]
    repeated = cancel(rep, visit_id).json()["state"]
    mirror.run()
    mirror.clock.advance(minutes=2)
    poll(mirror)

    assert (answered, repeated) == ("cancelled", "cancelled")
    assert state_of(rep, visit_id) == "cancelled"
    assert jobs_of(mirror.pg, visit_id) == []
    assert mirror.calendar.writes() == []


def test_eko503_k05_edge_a_caller_who_cannot_see_it_gets_the_missing_answer(
    mirror: Mirror,
) -> None:
    _, visit_id = deleted_in_google(mirror)
    other = mirror.login(REP_B, ["rep"])

    hidden = other.send("GET", f"{VISITS}/{visit_id}")
    nowhere = other.send("GET", f"{VISITS}/00000000-0000-4000-8000-000000000503")

    assert (hidden.status_code, hidden.json()) == (nowhere.status_code, nowhere.json())
    assert hidden.status_code == 404
