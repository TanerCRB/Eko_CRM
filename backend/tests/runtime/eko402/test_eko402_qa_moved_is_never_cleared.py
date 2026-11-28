"""EKO-4-02 K-01 (c), added by QA: Moved, once set, is never cleared by a later change that keeps
the start the visit now has.

The developer suite's second move always names a start different from the stored one, so a flag
re-derived on every change (`starts_at != new start`, the `or` with the stored flag dropped) still
reads true there; it survived as EKO-4-02/M-02. A change that keeps the moved start is the case
that separates "never cleared" from "re-derived". Runtime, on real PostgreSQL and the OIDC stub;
every value is synthetic.
"""

from typing import Any

import pytest

from tests.runtime.eko201.conftest import Browser
from tests.runtime.eko301.conftest import REP_A, Crm
from tests.runtime.eko401.conftest import (
    all_visits,
    customer,
    items,
    period,
    planned,
    read_visit,
    stored_visit,
    visit_body,
)
from tests.runtime.eko402.conftest import DAY, change_body, edit, ok, reschedule, times_body

pytestmark = pytest.mark.runtime

MOVED_START = (DAY, "12:00")
MOVED_END = (DAY, "13:00")


def moved_everywhere(browser: Browser, visit_id: str) -> set[bool]:
    """Moved as the by-id read, the all-visits list and the moved start's day list answer it."""
    found = {read_visit(browser, visit_id).json()["moved"]}
    for listed in (all_visits(browser), period(browser, DAY)):
        found |= {item["moved"] for item in items(listed) if item["id"] == visit_id}
    return found


@pytest.fixture
def rep_a(crm: Crm) -> Browser:
    return crm.login(REP_A, ["rep"])


def plan_one(browser: Browser) -> str:
    created = planned(browser, visit_body(customer(browser, "Gospodarstwo QA 402")))
    assert created["moved"] is False
    identifier: str = created["id"]
    return identifier


KEEPING_THE_MOVED_START: dict[str, dict[str, Any]] = {
    "own-address-only": change_body(MOVED_START, MOVED_END, own_address="Pole za stodołą"),
    "end-only": change_body(MOVED_START, (DAY, "14:30")),
    "same-start-and-end": change_body(MOVED_START, MOVED_END),
}


@pytest.mark.parametrize("how", ["edit", "reschedule"])
@pytest.mark.parametrize("body", sorted(KEEPING_THE_MOVED_START))
def test_qa_k01_a_change_keeping_the_moved_start_leaves_moved_set(
    crm: Crm, rep_a: Browser, how: str, body: str
) -> None:
    visit_id = plan_one(rep_a)
    if how == "edit":
        first = ok(edit(rep_a, visit_id, change_body(MOVED_START, MOVED_END)))
    else:
        first = ok(reschedule(rep_a, visit_id, times_body(MOVED_START, MOVED_END)))
    assert first["moved"] is True
    later = ok(edit(rep_a, visit_id, KEEPING_THE_MOVED_START[body]))
    # Non-vacuity: the later change was applied, and it kept the moved start.
    assert later["starts_at"] == first["starts_at"]
    assert later["moved"] is True
    assert moved_everywhere(rep_a, visit_id) == {True}
    assert stored_visit(crm.pg, visit_id)["moved"] is True


@pytest.mark.parametrize("body", sorted(KEEPING_THE_MOVED_START))
def test_qa_k01_contrast_the_same_change_on_a_visit_never_moved_leaves_moved_unset(
    crm: Crm, rep_a: Browser, body: str
) -> None:
    """One element changed: the visit was never moved, and it is planned at the start the later
    change names, so the same body leaves Moved false."""
    created = planned(
        rep_a, visit_body(customer(rep_a, "Gospodarstwo QA 402"), MOVED_START, MOVED_END)
    )
    visit_id = created["id"]
    later = ok(edit(rep_a, visit_id, KEEPING_THE_MOVED_START[body]))
    assert later["moved"] is False
    assert moved_everywhere(rep_a, visit_id) == {False}
    assert stored_visit(crm.pg, visit_id)["moved"] is False
