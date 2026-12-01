"""EKO-4-08 K-02 (Issue #283, Reviewer R-01 on PR #281; gate 1 G-3 A): a changed visit whose
read-back comes back empty keeps its stored row exactly as before, for edit and for reschedule,
which both go through `VisitStore._change`. The store's guard fails the request, and the
transaction whose scoped `UPDATE` wrote the row ends without a commit.

The new start differs from the stored one, so a change that was stored would also set Moved.
The read-back is emptied by the same instrumentation as K-01 (`EmptyReadBack`): the row the
`UPDATE` wrote stays in the request's open transaction. Runtime, on real PostgreSQL and the OIDC
stub; every value is synthetic.
"""

from collections.abc import Callable
from datetime import UTC, datetime

import httpx
import pytest

from tests.runtime.eko201.conftest import Browser, FakeClock
from tests.runtime.eko301.conftest import REP_A, Crm
from tests.runtime.eko401.conftest import customer, planned, raw_visit_row, visit_body
from tests.runtime.eko402.conftest import DAY, change_body, edit, ok, reschedule, times_body
from tests.runtime.eko408.conftest import EmptyReadBack, Unhandled

pytestmark = pytest.mark.runtime

GUARD = (RuntimeError, "a changed visit could not be read back")
# Well before the visit's end (11:00 Warsaw, 10:00Z), so Held cannot refuse the change.
BEFORE = datetime(2026, 11, 30, 7, 0, tzinfo=UTC)
# 12:00 to 13:00 Warsaw (CET) on DAY.
NEW_START = datetime(2026, 11, 30, 11, 0, tzinfo=UTC)
NEW_END = datetime(2026, 11, 30, 12, 0, tzinfo=UTC)

Change = Callable[[Browser, str], httpx.Response]


def edit_it(browser: Browser, visit_id: str) -> httpx.Response:
    body = change_body((DAY, "12:00"), (DAY, "13:00"), own_address="Leśna 3, Sokołów")
    return edit(browser, visit_id, body)


def reschedule_it(browser: Browser, visit_id: str) -> httpx.Response:
    return reschedule(browser, visit_id, times_body((DAY, "12:00"), (DAY, "13:00")))


CHANGES = [
    pytest.param(edit_it, id="edit"),
    pytest.param(reschedule_it, id="reschedule"),
]


class Scene:
    def __init__(self, crm: Crm) -> None:
        self.crm = crm
        crm.app.state.clock = FakeClock(BEFORE)
        self.rep_a: Browser = crm.login(REP_A, ["rep"])
        customer_id = customer(self.rep_a, "Gospodarstwo K02 408")
        body = visit_body(customer_id, (DAY, "10:00"), (DAY, "11:00"), own_address="Polna 8")
        created = planned(self.rep_a, body)
        assert (created["state"], created["moved"]) == ("planned", False)
        self.visit_id: str = created["id"]

    def raw(self) -> str:
        """Every column as text, `owner_subject` and `moved` among them."""
        return raw_visit_row(self.crm.pg, self.visit_id)


@pytest.fixture
def scene(crm: Crm) -> Scene:
    return Scene(crm)


@pytest.mark.parametrize("change", CHANGES)
def test_k02_change_with_an_empty_read_back_keeps_the_row_byte_equal(
    scene: Scene, empties: EmptyReadBack, unhandled: Unhandled, change: Change
) -> None:
    before = scene.raw()
    # The guard's own error, answered as every unhandled one is: not a mapped answer (K-06).
    assert change(scene.rep_a, scene.visit_id).status_code == 500
    assert unhandled.failures == [GUARD]
    assert empties.fired == 1
    assert scene.raw() == before


@pytest.mark.parametrize("change", CHANGES)
def test_k02_contrast_the_same_change_with_the_read_back_left_as_it_is_is_stored(
    scene: Scene, watches: EmptyReadBack, unhandled: Unhandled, change: Change
) -> None:
    before = scene.raw()
    shown = ok(change(scene.rep_a, scene.visit_id))
    assert watches.fired == 0
    assert unhandled.failures == []
    assert (shown["state"], shown["moved"]) == ("planned", True)
    assert datetime.fromisoformat(shown["starts_at"]) == NEW_START
    assert datetime.fromisoformat(shown["ends_at"]) == NEW_END
    assert scene.raw() != before
