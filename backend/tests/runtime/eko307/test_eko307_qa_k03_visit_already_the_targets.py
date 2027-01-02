"""EKO-3-07 K-03, QA contrast (the accepted draft's section 2: a visit "whose owner is not the
target" moves; section 4: each moved visit, and only a moved visit, is queued for the
calendars, as EKO-5-06 restates it): a future visit on a reassigned customer that the target
already owns does not move, so nothing is queued for it.

The K-03 tests never reassign a customer to a rep that already owns one of its future visits, so a
reassignment that rewrote such a visit to the same owner and queued a new event for it passed
them. Here rep A's customer X holds rep C's future visit; the same request
names C or B as the target, and only that differs. Runtime, on real PostgreSQL and the OIDC stub;
every value is synthetic.
"""

import pytest

from tests.runtime.eko201.conftest import FakeClock
from tests.runtime.eko301.conftest import MANAGER, REP_A, REP_B, Crm
from tests.runtime.eko307.conftest import (
    NOW,
    REP_C,
    Holdings,
    moved,
    owners,
    plant_holdings,
    queued,
    reassign,
)

pytestmark = pytest.mark.runtime


class Scene:
    """Rep A's X with the visits of `visit_times`, its `by_c` one owned by rep C; A, B, C and the
    manager logged in, so the copies of A, B and C record `rep`."""

    def __init__(self, crm: Crm, clock: FakeClock) -> None:
        assert clock.at == NOW
        self.crm = crm
        crm.login(REP_A, ["rep"])
        crm.login(REP_B, ["rep"])
        crm.login(REP_C, ["rep"])
        self.manager = crm.login(MANAGER, ["manager"])
        self.x: Holdings = plant_holdings(crm.pg, REP_A, "Gospodarstwo QA K03 X", NOW)


@pytest.fixture
def scene(crm: Crm, clock: FakeClock) -> Scene:
    return Scene(crm, clock)


def test_k03_qa_a_future_visit_the_target_already_owns_is_not_queued(scene: Scene) -> None:
    by_c = scene.x.visits["by_c"]
    moved(reassign(scene.manager, [scene.x.customer], REP_C))
    after = owners(scene.crm.pg, "visit")
    assert {after[visit_id] for visit_id in scene.x.future} == {REP_C}
    others = scene.x.future - {by_c}
    assert queued(scene.crm.pg) == {visit_id: (REP_C, NOW) for visit_id in others}
    assert by_c not in queued(scene.crm.pg)


def test_k03_qa_contrast_the_same_visit_is_queued_when_another_rep_is_the_target(
    scene: Scene,
) -> None:
    by_c = scene.x.visits["by_c"]
    moved(reassign(scene.manager, [scene.x.customer], REP_B))
    assert queued(scene.crm.pg)[by_c] == (REP_B, NOW)
    assert owners(scene.crm.pg, "visit")[by_c] == REP_B
