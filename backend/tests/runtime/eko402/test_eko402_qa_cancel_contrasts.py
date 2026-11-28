"""EKO-4-02 K-03 and K-05, added by QA: two cases the developer suite reached only through another
assertion.

- A Cancelled visit past its end is refused as cancelled, not as Held (the developer's assumption
  A-03, "Cancelled, then Held"): every Cancelled-visit refusal in the developer suite ran before
  the end, so swapping the two checks of `_unchanged` survived as EKO-4-02/M-19. The contrast is
  the same visit, past the same end, not cancelled.
- A cancel writes only the named visit, so a twin of the same owner, customer, start and end stays
  Planned. The K-05 scenario cancels a visit while building its scene, so a cancel losing its
  identifier condition fails there on a status, before the twin is compared (EKO-4-02/M-29).

Runtime, on real PostgreSQL and the OIDC stub; every value is synthetic.
"""

from datetime import UTC, datetime

import pytest

from tests.runtime.eko201.conftest import Browser, FakeClock
from tests.runtime.eko301.conftest import REP_A, Crm
from tests.runtime.eko401.conftest import (
    customer,
    planned_id,
    raw_visit_row,
    read_visit,
    status_and_json,
    visit_body,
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

pytestmark = pytest.mark.runtime

# 10:00 to 11:00 Warsaw (CET) on DAY ends at 10:00Z.
BEFORE = datetime(2026, 11, 30, 8, 0, tzinfo=UTC)
AFTER_THE_END = datetime(2026, 12, 5, 12, 0, tzinfo=UTC)
NEW = ((DAY, "12:00"), (DAY, "13:00"))


@pytest.fixture
def rep_a(crm: Crm) -> Browser:
    crm.app.state.clock = FakeClock(BEFORE)
    return crm.login(REP_A, ["rep"])


def refusals(browser: Browser, visit_id: str) -> list[tuple[int, object]]:
    return [
        status_and_json(edit(browser, visit_id, change_body(*NEW))),
        status_and_json(edit(browser, visit_id, change_body(own_address="Nowe pole"))),
        status_and_json(reschedule(browser, visit_id, times_body(*NEW))),
    ]


def test_qa_k03_a_cancelled_visit_past_its_end_is_refused_as_cancelled(
    crm: Crm, rep_a: Browser
) -> None:
    visit_id = planned_id(rep_a, visit_body(customer(rep_a, "Gospodarstwo QA 402 C")))
    ok(cancel(rep_a, visit_id))
    crm.app.state.clock = FakeClock(AFTER_THE_END)
    before = raw_visit_row(crm.pg, visit_id)
    assert refusals(rep_a, visit_id) == [CANCELLED] * 3
    assert raw_visit_row(crm.pg, visit_id) == before


def test_qa_k03_contrast_the_same_visit_not_cancelled_is_refused_as_held(
    crm: Crm, rep_a: Browser
) -> None:
    visit_id = planned_id(rep_a, visit_body(customer(rep_a, "Gospodarstwo QA 402 C")))
    crm.app.state.clock = FakeClock(AFTER_THE_END)
    before = raw_visit_row(crm.pg, visit_id)
    assert refusals(rep_a, visit_id) == [HELD] * 3
    assert raw_visit_row(crm.pg, visit_id) == before


def test_qa_k05_a_cancel_leaves_a_twin_visit_planned(crm: Crm, rep_a: Browser) -> None:
    body = visit_body(customer(rep_a, "Gospodarstwo QA 402 T"), own_address="Pole przy drodze")
    named, twin = planned_id(rep_a, body), planned_id(rep_a, body)
    twin_before = raw_visit_row(crm.pg, twin)
    assert ok(cancel(rep_a, named))["state"] == "cancelled"
    assert raw_visit_row(crm.pg, twin) == twin_before
    assert read_visit(rep_a, twin).json()["state"] == "planned"
    # Contrast: the named visit's row did change.
    assert read_visit(rep_a, named).json()["state"] == "cancelled"
