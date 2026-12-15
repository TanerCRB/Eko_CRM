"""EKO-5-04 K-06 (VIS-11; the EKO-5-04 addendum, Q-A1 A, Q-A6 A): a decision on a visit that is
not Awaiting decision (Planned, Held, Cancelled, or already decided) is refused 409 `not awaiting
decision` with the visit, its event records and the job queue byte-equal and nothing sent; two
decisions at once on one visit give one success and at most one create; the VIS-10 reschedule and
cancel of a Planned visit still succeed. Also the K-04 runtime check: the reads a postponed
session makes write nothing, so the visit stays Awaiting decision, its row byte-equal.

Runtime, on real PostgreSQL 18, the OIDC stub and the Google test double; every value is synthetic.
"""

from collections.abc import Callable

import httpx
import pytest

from tests.runtime.eko201.conftest import Browser
from tests.runtime.eko301.conftest import REP_A
from tests.runtime.eko502.conftest import (
    Mirror,
    cancel,
    make_customer,
    plan,
    read,
    records,
    reschedule,
)
from tests.runtime.eko503.conftest import mirrored
from tests.runtime.eko504.conftest import (
    NOT_AWAITING,
    after_the_end,
    answer,
    at_once,
    decide_cancel,
    decide_reschedule,
    deleted_in_google,
    drain,
    linked,
    prompt,
    prompted_ids,
    stored,
)

pytestmark = pytest.mark.runtime

GRANT = "rt-k06-504"
Decision = Callable[[Browser, str], httpx.Response]
DECISIONS: dict[str, Decision] = {
    "reschedule": lambda browser, visit_id: decide_reschedule(browser, visit_id),
    "cancel": lambda browser, visit_id: decide_cancel(browser, visit_id),
}


def planned_visit(mirror: Mirror, rep: Browser) -> tuple[str, Browser]:
    visit_id, _ = mirrored(mirror, rep)
    return visit_id, rep


def held_visit(mirror: Mirror, rep: Browser) -> tuple[str, Browser]:
    visit_id, _ = mirrored(mirror, rep)
    return visit_id, after_the_end(mirror, REP_A, ["rep"])


def cancelled_visit(mirror: Mirror, rep: Browser) -> tuple[str, Browser]:
    visit_id, _ = mirrored(mirror, rep)
    cancel(rep, visit_id)
    drain(mirror)
    return visit_id, rep


STATES: dict[str, tuple[Callable[[Mirror, Browser], tuple[str, Browser]], str]] = {
    "planned": (planned_visit, "planned"),
    "held": (held_visit, "held"),
    "cancelled": (cancelled_visit, "cancelled"),
}


@pytest.mark.parametrize("decision", sorted(DECISIONS))
@pytest.mark.parametrize("state", sorted(STATES))
def test_eko504_k06_a_decision_on_a_visit_not_awaiting_decision_is_refused(
    mirror: Mirror, state: str, decision: str
) -> None:
    rep = linked(mirror, REP_A, ["rep"], GRANT)
    make, shown = STATES[state]
    visit_id, rep = make(mirror, rep)
    assert read(rep, visit_id)["state"] == shown
    before = stored(mirror.pg, visit_id)
    mirror.calendar.forget()

    response = DECISIONS[decision](rep, visit_id)
    drain(mirror)

    assert answer(response) == NOT_AWAITING
    assert stored(mirror.pg, visit_id) == before
    assert mirror.calendar.writes() == []


@pytest.mark.parametrize("decision", sorted(DECISIONS))
def test_eko504_k06_contrast_awaiting_decision_after_its_end_is_accepted(
    mirror: Mirror, decision: str
) -> None:
    rep = linked(mirror, REP_A, ["rep"], GRANT)
    visit_id, _ = deleted_in_google(mirror, rep, GRANT)
    rep = after_the_end(mirror, REP_A, ["rep"])

    response = DECISIONS[decision](rep, visit_id)

    assert response.status_code == 200, response.text[:300]


@pytest.mark.parametrize(
    "first, second",
    [("reschedule", "reschedule"), ("reschedule", "cancel"), ("cancel", "reschedule"),
     ("cancel", "cancel")],
)  # fmt: skip
def test_eko504_k06_a_repeated_decision_is_refused_one_create_in_total(
    mirror: Mirror, first: str, second: str
) -> None:
    rep = linked(mirror, REP_A, ["rep"], GRANT)
    visit_id, _ = deleted_in_google(mirror, rep, GRANT)
    accepted = DECISIONS[first](rep, visit_id)
    assert accepted.status_code == 200, accepted.text[:300]
    before = stored(mirror.pg, visit_id)

    refused = DECISIONS[second](rep, visit_id)
    drain(mirror)

    assert answer(refused) == NOT_AWAITING
    assert stored(mirror.pg, visit_id)["visit"] == before["visit"]
    inserts = mirror.calendar.all("insert")
    assert len(inserts) == (1 if first == "reschedule" else 0)
    assert len(records(mirror.pg, visit_id)) == (2 if first == "reschedule" else 1)


@pytest.mark.parametrize(
    "pair", [("reschedule", "reschedule"), ("reschedule", "cancel"), ("cancel", "cancel")]
)
def test_eko504_k06_two_decisions_at_once_one_succeeds_and_at_most_one_create(
    mirror: Mirror, pair: tuple[str, str]
) -> None:
    rep = linked(mirror, REP_A, ["rep"], GRANT)
    other_tab = mirror.login(REP_A, ["rep"])
    visit_id, _ = deleted_in_google(mirror, rep, GRANT)

    answers = at_once(
        mirror.pg,
        visit_id,
        [
            lambda: DECISIONS[pair[0]](rep, visit_id),
            lambda: DECISIONS[pair[1]](other_tab, visit_id),
        ],
    )
    drain(mirror)

    statuses = sorted(response.status_code for response in answers)
    assert statuses == [200, 409], [r.text[:200] for r in answers]
    [refused] = [r for r in answers if r.status_code == 409]
    assert answer(refused) == NOT_AWAITING
    [won] = [r for r in answers if r.status_code == 200]
    rescheduled = won.json()["state"] == "planned"
    assert len(mirror.calendar.all("insert")) == (1 if rescheduled else 0)
    assert len(records(mirror.pg, visit_id)) == (2 if rescheduled else 1)


def test_eko504_k06_the_vis10_reschedule_and_cancel_of_a_planned_visit_still_succeed(
    mirror: Mirror,
) -> None:
    rep = linked(mirror, REP_A, ["rep"], GRANT)
    visit_id = plan(rep, make_customer(rep))

    moved = reschedule(rep, visit_id, ("2026-12-02", "09:00"), ("2026-12-02", "10:00"))
    cancelled = cancel(rep, visit_id)

    assert (moved.json()["state"], moved.json()["moved"]) == ("planned", True)
    assert cancelled.json()["state"] == "cancelled"


def test_eko504_k04_a_postponed_sessions_reads_write_nothing(mirror: Mirror) -> None:
    """K-04's runtime check: postponing sends nothing, so the reads a session makes while the
    prompt is postponed (the prompt read on every page, the visit, the list) leave the visit
    Awaiting decision with its row, records and the queue byte-equal."""
    rep = linked(mirror, REP_A, ["rep"], GRANT)
    visit_id, _ = deleted_in_google(mirror, rep, GRANT)
    before = stored(mirror.pg, visit_id)

    for _ in range(3):
        assert prompted_ids(rep) == [visit_id]
        assert read(rep, visit_id)["state"] == "awaiting_decision"
        assert rep.send("GET", "/api/visits").status_code == 200
    later = mirror.login(REP_A, ["rep"])
    assert prompt(later).json()["items"][0]["id"] == visit_id

    assert stored(mirror.pg, visit_id) == before
    assert mirror.calendar.writes() == []
