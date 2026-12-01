"""EKO-4-08 QA (ADR-0003-C44, the M-20 re-run the Architect asked for): another rep's change of a
visit leaves that visit's row byte-equal, and the row is judged before the answer.

Today the owner condition in the change `UPDATE` refuses the write. Without it (M-20), the
`UPDATE` writes the other owner's row and only the read-back under the caller's own scope finds
nothing; since EKO-4-08 that read-back runs before the commit, so the write rolls back. Checking
the row first makes this test tell the two kill reasons apart: under M-20 it fails on the answer
(a 500, the row untouched), and under M-20 with the commit moved back before the read-back it
fails on the row. Runtime, on real PostgreSQL and the OIDC stub; every value is synthetic.
"""

from collections.abc import Callable
from datetime import UTC, datetime

import httpx
import pytest

from tests.runtime.eko201.conftest import Browser, FakeClock
from tests.runtime.eko301.conftest import REP_A, REP_B, Crm
from tests.runtime.eko401.conftest import (
    NOT_FOUND,
    customer,
    planned_id,
    raw_visit_row,
    status_and_json,
    visit_body,
)
from tests.runtime.eko402.conftest import DAY, change_body, edit, ok, reschedule, times_body

pytestmark = pytest.mark.runtime

# Well before the visit's end (11:00 Warsaw, 10:00Z), so Held cannot refuse the change.
BEFORE = datetime(2026, 11, 30, 7, 0, tzinfo=UTC)
NEW = ((DAY, "12:00"), (DAY, "13:00"))

Change = Callable[[Browser, str], httpx.Response]
CHANGES = [
    pytest.param(lambda b, v: edit(b, v, change_body(*NEW)), id="edit"),
    pytest.param(lambda b, v: reschedule(b, v, times_body(*NEW)), id="reschedule"),
]


class Scene:
    def __init__(self, crm: Crm) -> None:
        self.crm = crm
        crm.app.state.clock = FakeClock(BEFORE)
        self.rep_a: Browser = crm.login(REP_A, ["rep"])
        self.rep_b: Browser = crm.login(REP_B, ["rep"])
        of_a = customer(self.rep_a, "Gospodarstwo QA 408")
        self.visit_id = planned_id(self.rep_a, visit_body(of_a, (DAY, "10:00"), (DAY, "11:00")))

    def raw(self) -> str:
        return raw_visit_row(self.crm.pg, self.visit_id)


@pytest.fixture
def scene(crm: Crm) -> Scene:
    return Scene(crm)


@pytest.mark.parametrize("change", CHANGES)
def test_qa_another_reps_change_leaves_the_row_byte_equal_whatever_the_answer(
    scene: Scene, change: Change
) -> None:
    before = scene.raw()
    response = change(scene.rep_b, scene.visit_id)
    # The row first: what reached the database, whatever the request was answered.
    assert scene.raw() == before
    # The status before the body: an unhandled failure's 500 carries no JSON.
    assert response.status_code == NOT_FOUND[0]
    assert status_and_json(response) == NOT_FOUND


@pytest.mark.parametrize("change", CHANGES)
def test_qa_contrast_the_owner_making_the_same_change_rewrites_the_row(
    scene: Scene, change: Change
) -> None:
    before = scene.raw()
    ok(change(scene.rep_a, scene.visit_id))
    assert scene.raw() != before
