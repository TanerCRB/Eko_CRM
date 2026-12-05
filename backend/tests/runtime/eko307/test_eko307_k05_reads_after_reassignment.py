"""EKO-3-07 K-05 (ACC-4, PRH-4, C-4 A, G-6 A, G-7 A, G-11 A; the accepted draft's section 3,
restating ADR-0003-C42 and C45; ADR-0003-C53): after a reassignment each party reads exactly what
C-4 A allows, through one visit predicate in every read and list, and the old owner's answers
carry no customer value.

Rules: a customer and its actions are visible by the customer's owner (C41, C47, unchanged); a
visit when the caller owns the visit or its customer; a note when the caller owns its customer, or
authored it on a visit the caller owns. Customer values reach a visit answer only when the
caller's scope holds the customer, checked in the JSON payload. Rep A's customer X holds A's ended
visit P with A's note n1 and the manager's n2, A's note n3 on X itself, a future visit F with A's
note n4, and open and closed actions; X then moves to rep B. Runtime, on real PostgreSQL and the
OIDC stub; every value is synthetic.
"""

from datetime import UTC, datetime, timedelta
from typing import Any

import httpx
import pytest

from tests.runtime.eko201.conftest import Browser, FakeClock
from tests.runtime.eko301.conftest import MANAGER, REP_A, REP_B, Crm
from tests.runtime.eko307.conftest import (
    NOW,
    REP_C,
    moved,
    plant_customer,
    plant_visit,
    reassign,
)
from tests.runtime.eko401.conftest import all_visits, ids, period, read_visit
from tests.runtime.eko403.conftest import customer_notes, listed_ids, plant_note, visit_notes
from tests.runtime.eko404.conftest import (
    DONE,
    TO_DO,
    of_customer,
    of_note,
    plant_action,
    read,
)

pytestmark = pytest.mark.runtime

NAME = "Gospodarstwo Iksińskich K05"
STREET = "ul. Polna 5"
TOWN = "Żnin"
CONTACT = "+48601307505"
# Warsaw dates: P ended the day before the instant, F starts the day after it.
P_DAY, F_DAY = "2026-11-11", "2026-11-13"
ADDRESS_KEYS = ("street", "postal_code", "town", "voivodeship", "county")


class Scene:
    def __init__(self, crm: Crm, clock: FakeClock, archived: bool = False) -> None:
        assert clock.at == NOW
        self.crm = crm
        pg = crm.pg
        self.rep_a: Browser = crm.login(REP_A, ["rep"])
        self.rep_b: Browser = crm.login(REP_B, ["rep"])
        self.manager: Browser = crm.login(MANAGER, ["manager"])
        self.x = plant_customer(
            pg,
            REP_A,
            NAME,
            street=STREET,
            town=TOWN,
            contact=CONTACT,
            archived_at=datetime(2026, 11, 1, tzinfo=UTC) if archived else None,
        )
        hour, day = timedelta(hours=1), timedelta(days=1)
        self.p = plant_visit(pg, REP_A, self.x, NOW - day, NOW - day + hour)
        self.f = plant_visit(pg, REP_A, self.x, NOW + day, NOW + day + hour)
        self.n1 = plant_note(pg, REP_A, self.x, "Notatka n1", self.p)
        self.n2 = plant_note(pg, MANAGER, self.x, "Notatka n2", self.p, by_manager=True)
        self.n3 = plant_note(pg, REP_A, self.x, "Notatka n3")
        self.n4 = plant_note(pg, REP_A, self.x, "Notatka n4", self.f)
        self.open = plant_action(pg, self.n3, REP_A, REP_A, status=TO_DO)
        self.closed = plant_action(pg, self.n3, REP_A, REP_A, status=DONE)

    @property
    def notes(self) -> set[str]:
        return {self.n1, self.n2, self.n3, self.n4}

    @property
    def actions(self) -> set[str]:
        return {self.open, self.closed}

    def reassign(self) -> None:
        moved(reassign(self.manager, [self.x], REP_B))


@pytest.fixture(params=["active", "archived"])
def scene(crm: Crm, clock: FakeClock, request: pytest.FixtureRequest) -> Scene:
    built = Scene(crm, clock, archived=request.param == "archived")
    built.reassign()
    return built


@pytest.fixture
def before(crm: Crm, clock: FakeClock) -> Scene:
    return Scene(crm, clock)


def missing(response: httpx.Response) -> bool:
    return response.status_code == 404 and response.json() == {"detail": "not found"}


def customer_of(response: httpx.Response) -> dict[str, Any]:
    assert response.status_code == 200, response.text[:300]
    found: dict[str, Any] = response.json()["customer"]
    return found


def listed_customers(browser: Browser, **query: str) -> set[str]:
    response = browser.send("GET", "/api/customers", params={"state": "both", **query})
    assert response.status_code == 200, response.text[:300]
    return {item["id"] for item in response.json()["items"]}


def test_k05_the_old_owner_gets_the_missing_answer_for_the_customer_and_what_moved(
    scene: Scene,
) -> None:
    a = scene.rep_a
    assert missing(a.send("GET", f"/api/customers/{scene.x}"))
    assert missing(customer_notes(a, scene.x))
    assert missing(of_customer(a, scene.x))
    assert missing(read_visit(a, scene.f))
    for note in (scene.n2, scene.n3, scene.n4):
        assert missing(of_note(a, note)), note
    for action in scene.actions:
        assert missing(read(a, action)), action
    every_action = a.send("GET", "/api/actions")
    assert every_action.status_code == 200
    assert not scene.actions & {item["id"] for item in every_action.json()["items"]}


def test_k05_the_customer_and_its_future_visit_leave_the_old_owners_lists(scene: Scene) -> None:
    a = scene.rep_a
    assert scene.x not in listed_customers(a)
    for term in (NAME, TOWN, CONTACT):
        assert scene.x not in listed_customers(a, q=term), term
    assert scene.f not in ids(all_visits(a))
    assert scene.f not in ids(period(a, F_DAY))


def test_k05_the_old_owner_reads_its_past_visit_without_customer_values(scene: Scene) -> None:
    a = scene.rep_a
    shown = customer_of(read_visit(a, scene.p))
    assert shown == {"id": scene.x, "name": None, **dict.fromkeys(ADDRESS_KEYS)}
    assert ids(period(a, P_DAY)) == [scene.p]
    listed = [item for item in period(a, P_DAY).json()["items"] if item["id"] == scene.p]
    assert listed[0]["customer"] == shown
    assert scene.p in ids(all_visits(a))
    for response in (read_visit(a, scene.p), period(a, P_DAY), all_visits(a)):
        assert NAME not in response.text and STREET not in response.text


def test_k05_the_old_owner_lists_on_its_past_visit_only_its_own_note(scene: Scene) -> None:
    assert listed_ids(visit_notes(scene.rep_a, scene.p)) == [scene.n1]


def test_k05_the_new_owner_reads_the_full_history_with_customer_values(scene: Scene) -> None:
    b = scene.rep_b
    for visit in (scene.p, scene.f):
        shown = customer_of(read_visit(b, visit))
        assert (shown["id"], shown["name"], shown["street"], shown["town"]) == (
            scene.x, NAME, STREET, TOWN
        )  # fmt: skip
    assert scene.p in ids(period(b, P_DAY))
    assert scene.f in ids(period(b, F_DAY))
    assert {scene.p, scene.f} <= set(ids(all_visits(b)))
    assert set(listed_ids(customer_notes(b, scene.x))) == scene.notes
    assert set(listed_ids(visit_notes(b, scene.p))) == {scene.n1, scene.n2}
    assert listed_ids(visit_notes(b, scene.f)) == [scene.n4]
    for action in scene.actions:
        assert read(b, action).status_code == 200


def test_k05_the_manager_reads_everything(scene: Scene) -> None:
    m = scene.manager
    shown = customer_of(read_visit(m, scene.p))
    assert (shown["name"], shown["street"]) == (NAME, STREET)
    assert set(listed_ids(customer_notes(m, scene.x))) == scene.notes
    assert set(listed_ids(visit_notes(m, scene.p))) == {scene.n1, scene.n2}
    for action in scene.actions:
        assert read(m, action).status_code == 200


def test_k05_contrast_before_the_reassignment_a_reads_all_of_x_and_b_none(before: Scene) -> None:
    a, b = before.rep_a, before.rep_b
    assert a.send("GET", f"/api/customers/{before.x}").status_code == 200
    assert customer_of(read_visit(a, before.p))["name"] == NAME
    assert set(listed_ids(customer_notes(a, before.x))) == before.notes
    assert set(listed_ids(visit_notes(a, before.p))) == {before.n1, before.n2}
    for visit in (before.p, before.f):
        assert missing(read_visit(b, visit))
    assert missing(customer_notes(b, before.x))
    for action in before.actions:
        assert missing(read(b, action))


def test_k05_edge_a_past_visit_rep_c_owns_on_bs_customer_is_visible_to_b(
    crm: Crm, clock: FakeClock
) -> None:
    assert clock.at == NOW
    b = crm.login(REP_B, ["rep"])
    c = crm.login(REP_C, ["rep"])
    owned_by_b = plant_customer(crm.pg, REP_B, "Gospodarstwo Be", street=STREET)
    planted = plant_visit(crm.pg, REP_C, owned_by_b, NOW - timedelta(days=1),
                          NOW - timedelta(days=1) + timedelta(hours=1))  # fmt: skip
    assert customer_of(read_visit(b, planted))["name"] == "Gospodarstwo Be"
    assert planted in ids(period(b, P_DAY))
    assert planted in ids(all_visits(b))
    # The visit's owner reads it too, without the customer it does not own.
    assert customer_of(read_visit(c, planted)) == {
        "id": owned_by_b, "name": None, **dict.fromkeys(ADDRESS_KEYS)
    }  # fmt: skip


def test_k05_edge_an_old_planted_visit_on_another_reps_customer_loses_its_values(
    crm: Crm, clock: FakeClock
) -> None:
    assert clock.at == NOW
    a = crm.login(REP_A, ["rep"])
    elsewhere = plant_customer(crm.pg, REP_B, "Gospodarstwo Gdzie Indziej", street=STREET)
    planted = plant_visit(crm.pg, REP_A, elsewhere, NOW + timedelta(days=1),
                          NOW + timedelta(days=1, hours=1))  # fmt: skip
    shown = customer_of(read_visit(a, planted))
    assert shown == {"id": elsewhere, "name": None, **dict.fromkeys(ADDRESS_KEYS)}
    assert "Gospodarstwo Gdzie Indziej" not in all_visits(a).text
