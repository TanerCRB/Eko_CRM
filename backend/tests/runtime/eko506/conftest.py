"""EKO-5-06 carriers: EKO-5-04's (the shipped `create_app()` on real PostgreSQL 18, the local OIDC
stub, a real session per synthetic staff member, the application's clock the test's, the Google
test double with one primary calendar per grant, the worker's visit-job pass and calendar poll),
bound here by name, with the manager's reassignment. Every value is synthetic (ADR-0005).
"""

from dataclasses import dataclass
from typing import Any

import pytest

from tests.runtime.eko201.conftest import Browser
from tests.runtime.eko301.conftest import MANAGER, REP_A, REP_B
from tests.runtime.eko502.conftest import Mirror, make_customer, plan, records
from tests.runtime.eko504 import conftest as eko504
from tests.runtime.eko504.conftest import linked

pg = eko504.pg
clean = eko504.clean
stub = eko504.stub
clock = eko504.clock
make_app = eko504.make_app
browser_for = eko504.browser_for
clean_customers = eko504.clean_customers
clean_links = eko504.clean_links
double = eko504.double
mirror = eko504.mirror

GRANT_A = "rt-a-506"
GRANT_B = "rt-b-506"
REASSIGN = "/api/customers/reassign"


@dataclass
class Scene:
    """Rep A, whose customer and visit are mirrored in A's calendar, rep B and the manager."""

    mirror: Mirror
    rep_a: Browser
    rep_b: Browser
    manager: Browser
    customer: str
    visit: str
    first_event: str

    def reassign(self, target: str) -> None:
        response = self.manager.send(
            "POST", REASSIGN, json={"customer_ids": [self.customer], "target": target}
        )
        assert response.status_code == 204, response.text[:300]

    def record_of(self, event_id: str) -> dict[str, Any]:
        [found] = [r for r in records(self.mirror.pg, self.visit) if r["event_id"] == event_id]
        return found

    def newest(self) -> dict[str, Any]:
        return records(self.mirror.pg, self.visit)[-1]


def scene_of(mirror: Mirror, *, b_linked: bool = True) -> Scene:
    rep_a = linked(mirror, REP_A, ["rep"], GRANT_A)
    rep_b = (
        linked(mirror, REP_B, ["rep"], GRANT_B) if b_linked else mirror.login(REP_B, ["rep"])
    )  # fmt: skip
    manager = mirror.login(MANAGER, ["manager"])
    customer = make_customer(rep_a)
    visit = plan(rep_a, customer)
    mirror.run()
    [first] = records(mirror.pg, visit)
    assert first["state"] == "confirmed", first
    assert set(mirror.calendar.live(GRANT_A)) == {first["event_id"]}
    mirror.calendar.forget()
    # A later record is created at a later instant, so `records` orders them.
    mirror.clock.advance(seconds=1)
    return Scene(mirror, rep_a, rep_b, manager, customer, visit, str(first["event_id"]))


@pytest.fixture
def scene(mirror: Mirror) -> Scene:
    return scene_of(mirror)


def plant_mark(mirror: Mirror, visit_id: str, previous: str) -> None:
    """A mark as a reassignment stored it before EKO-5-06."""
    mirror.pg.rows(
        "INSERT INTO visit_calendar_transfer (visit_id, from_owner_subject, reassigned_at) "
        "VALUES (%s, %s, '2026-11-12T08:00:00Z') RETURNING visit_id",
        (visit_id, previous),
    )


def reassigned_before_this_release(scene: Scene, target: str, previous: str) -> None:
    """The customer and the visit owned by `target` and the visit marked, nothing queued: what a
    reassignment left behind before EKO-5-06."""
    pg = scene.mirror.pg
    pg.rows(
        "UPDATE customer SET owner_subject = %s WHERE id = %s RETURNING id",
        (target, scene.customer),
    )
    pg.rows("UPDATE visit SET owner_subject = %s WHERE id = %s RETURNING id", (target, scene.visit))
    plant_mark(scene.mirror, scene.visit, previous)


def mark_count(mirror: Mirror) -> int:
    [(count,)] = mirror.pg.rows("SELECT count(*) FROM visit_calendar_transfer")
    return int(count)
