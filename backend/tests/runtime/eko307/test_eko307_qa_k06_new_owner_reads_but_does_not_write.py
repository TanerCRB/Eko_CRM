"""EKO-3-07 K-06, QA contrast (G-10 A, G-11 A; ADR-0003-C44 as restated): a rep that reads a
future visit only because it owns the visit's customer cannot change, reschedule or cancel it;
the answer is 403 `not permitted` and the visit stays byte-equal.

The K-06 tests prove the new owner's refusal on P, a visit that has ended, so the change statement
writes nothing whether or not it carries the visit-owner condition: the state does the refusing.
Here the visit starts the day after the instant, so only the owner condition stops the write. Rep
B owns customer V; rep C's future visit G and B's own future visit H are on V, planted as the
restated C42 planted clause allows. The contrast is the same request on H: the only difference is
who owns the visit. Runtime, on real PostgreSQL and the OIDC stub; every value is synthetic.
"""

from datetime import timedelta

import httpx
import pytest

from tests.runtime.eko201.conftest import Browser, FakeClock
from tests.runtime.eko301.conftest import REP_B, Crm
from tests.runtime.eko307.conftest import (
    NOT_PERMITTED,
    NOW,
    REP_C,
    plant_customer,
    plant_visit,
    snapshot,
    status_and_json,
)
from tests.runtime.eko401.conftest import read_visit
from tests.runtime.eko402.conftest import cancel, change_body, edit, reschedule

pytestmark = pytest.mark.runtime

# Warsaw date of the visits: the day after the instant.
DAY = "2026-11-13"


class Scene:
    def __init__(self, crm: Crm, clock: FakeClock) -> None:
        assert clock.at == NOW
        self.crm = crm
        self.rep_b: Browser = crm.login(REP_B, ["rep"])
        crm.login(REP_C, ["rep"])
        self.v = plant_customer(crm.pg, REP_B, "Gospodarstwo QA K06 V")
        starts = NOW + timedelta(days=1)
        self.g = plant_visit(crm.pg, REP_C, self.v, starts, starts + timedelta(hours=1))
        self.h = plant_visit(crm.pg, REP_B, self.v, starts, starts + timedelta(hours=1))


@pytest.fixture
def scene(crm: Crm, clock: FakeClock) -> Scene:
    return Scene(crm, clock)


def writes(browser: Browser, visit_id: str) -> dict[str, httpx.Response]:
    times = change_body((DAY, "10:00"), (DAY, "11:00"))
    return {
        "change": edit(browser, visit_id, times),
        "reschedule": reschedule(browser, visit_id, times),
        "cancel": cancel(browser, visit_id),
    }


def test_k06_qa_the_customers_owner_reads_a_future_visit_it_does_not_own_but_cannot_write_it(
    scene: Scene,
) -> None:
    assert read_visit(scene.rep_b, scene.g).status_code == 200
    before = snapshot(scene.crm.pg)
    for name, response in writes(scene.rep_b, scene.g).items():
        assert status_and_json(response) == NOT_PERMITTED, (name, response.text[:300])
    assert snapshot(scene.crm.pg) == before


def test_k06_qa_contrast_the_same_writes_on_its_own_visit_succeed(scene: Scene) -> None:
    for name, response in writes(scene.rep_b, scene.h).items():
        assert response.status_code == 200, (name, response.text[:300])
