"""EKO-4-08 K-01 (Issue #283, Reviewer R-01 on PR #281; gate 1 G-3 A): a planned visit whose
read-back comes back empty is not stored. The store's guard fails the request, and the
transaction that inserted the row ends without a commit.

The read-back is emptied by test instrumentation on the application's own engine (see
`EmptyReadBack`): it swaps the visit identifier in the read-back's parameters, so the inserted
row stays in the request's open transaction and only the missing commit keeps it out of the
database. Runtime, on real PostgreSQL and the OIDC stub; every value is synthetic.
"""

from datetime import UTC, datetime

import pytest

from tests.runtime.eko201.conftest import Browser, FakeClock
from tests.runtime.eko301.conftest import REP_A, Crm
from tests.runtime.eko401.conftest import (
    customer,
    plan,
    planned,
    raw_visit_row,
    stored_visit,
    visit_body,
)
from tests.runtime.eko402.conftest import DAY
from tests.runtime.eko408.conftest import EmptyReadBack, Unhandled

pytestmark = pytest.mark.runtime

GUARD = (RuntimeError, "a planned visit could not be read back")
# Well before every visit below, so each is planned and none is Held.
BEFORE = datetime(2026, 11, 30, 7, 0, tzinfo=UTC)
ADDRESS = "Polna 8, Siedlce"
# 12:00 to 13:00 Warsaw (CET) on DAY.
NEW_START = datetime(2026, 11, 30, 11, 0, tzinfo=UTC)
NEW_END = datetime(2026, 11, 30, 12, 0, tzinfo=UTC)


class Scene:
    def __init__(self, crm: Crm) -> None:
        self.crm = crm
        crm.app.state.clock = FakeClock(BEFORE)
        self.rep_a: Browser = crm.login(REP_A, ["rep"])
        self.customer_id = customer(self.rep_a, "Gospodarstwo K01 408")
        self.other_id: str = planned(
            self.rep_a, visit_body(self.customer_id, (DAY, "10:00"), (DAY, "11:00"))
        )["id"]
        self.other_before = raw_visit_row(crm.pg, self.other_id)

    def body(self) -> dict[str, object]:
        return visit_body(self.customer_id, (DAY, "12:00"), (DAY, "13:00"), own_address=ADDRESS)

    def rep_count(self) -> int:
        [(count,)] = self.crm.pg.rows(
            "SELECT count(*) FROM visit WHERE owner_subject = %s", (REP_A,)
        )
        return int(count)

    def stored(self, visit_id: str) -> bool:
        [(count,)] = self.crm.pg.rows("SELECT count(*) FROM visit WHERE id = %s", (visit_id,))
        return int(count) == 1


@pytest.fixture
def scene(crm: Crm) -> Scene:
    return Scene(crm)


def test_k01_create_with_an_empty_read_back_stores_nothing(
    scene: Scene, empties: EmptyReadBack, unhandled: Unhandled
) -> None:
    count = scene.rep_count()
    # The guard's own error, answered as every unhandled one is: not a mapped answer (K-06).
    assert plan(scene.rep_a, scene.body()).status_code == 500
    assert unhandled.failures == [GUARD]
    assert empties.fired == 1
    [inserted] = empties.inserted
    assert not scene.stored(inserted)
    assert scene.rep_count() == count
    assert raw_visit_row(scene.crm.pg, scene.other_id) == scene.other_before


def test_k01_after_the_failed_plan_the_next_plan_by_the_same_rep_is_stored(
    scene: Scene, empties: EmptyReadBack, unhandled: Unhandled
) -> None:
    count = scene.rep_count()
    assert plan(scene.rep_a, scene.body()).status_code == 500
    assert unhandled.failures == [GUARD]
    # The pooled connection came back rolled back, not stuck in an aborted transaction.
    created = planned(scene.rep_a, scene.body())
    assert unhandled.failures == [GUARD]
    assert empties.fired == 1
    failed, stored = empties.inserted
    assert created["id"] == stored
    assert not scene.stored(failed)
    assert scene.stored(stored)
    assert scene.rep_count() == count + 1
    assert raw_visit_row(scene.crm.pg, scene.other_id) == scene.other_before


def test_k01_contrast_the_same_plan_with_the_read_back_left_as_it_is_is_stored(
    scene: Scene, watches: EmptyReadBack, unhandled: Unhandled
) -> None:
    count = scene.rep_count()
    created = planned(scene.rep_a, scene.body())
    assert watches.fired == 0
    assert unhandled.failures == []
    assert watches.inserted == [created["id"]]
    row = stored_visit(scene.crm.pg, created["id"])
    assert (row["customer_id"], row["owner_subject"]) == (scene.customer_id, REP_A)
    assert (row["starts_at"], row["ends_at"]) == (NEW_START, NEW_END)
    assert (row["own_address"], row["moved"], row["cancelled"]) == (ADDRESS, False, False)
    assert scene.rep_count() == count + 1
    assert raw_visit_row(scene.crm.pg, scene.other_id) == scene.other_before
