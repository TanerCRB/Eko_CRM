"""EKO-3-07 K-06 (G-10 A; the accepted draft's section 3, restating ADR-0003-C44, the visit-note
create of C45 and C46; ADR-0003-C53): after a reassignment no rep writes through a record it can
read only as the previous owner of a visit, or as the new owner of a visit it does not own.

For a caller holding `rep` without `manager`, a write needs both the record and its customer in its
scope. Every refused case names a record the caller can still read, so the answer is 403 `not
permitted`, never the missing answer; a record it cannot read stays the missing answer. Rep A's
customer X (A's ended visit P with A's note n1, A's note n3 on X, future visit F) moves to rep B.
Runtime, on real PostgreSQL and the OIDC stub; every value is synthetic.
"""

from datetime import UTC, datetime, timedelta

import httpx
import pytest

from tests.runtime.eko201.conftest import Browser, FakeClock
from tests.runtime.eko301.conftest import MANAGER, REP_A, REP_AND_MANAGER, REP_B, Crm
from tests.runtime.eko307.conftest import (
    NOT_FOUND,
    NOT_PERMITTED,
    NOW,
    moved,
    plant_customer,
    plant_visit,
    reassign,
    snapshot,
    status_and_json,
)
from tests.runtime.eko402.conftest import cancel, change_body, edit
from tests.runtime.eko403.conftest import add_to_visit, edit_note, plant_note
from tests.runtime.eko404.conftest import DONE, TO_DO, body, change, create, plant_action

pytestmark = pytest.mark.runtime

# Warsaw dates: P ended on 2026-11-11, F starts on 2026-11-13.
F_DAY = "2026-11-13"


class Scene:
    def __init__(self, crm: Crm, clock: FakeClock) -> None:
        assert clock.at == NOW
        self.crm = crm
        pg = crm.pg
        self.rep_a: Browser = crm.login(REP_A, ["rep"])
        self.rep_b: Browser = crm.login(REP_B, ["rep"])
        self.manager: Browser = crm.login(MANAGER, ["manager"])
        self.x = plant_customer(pg, REP_A, "Gospodarstwo K06 X")
        hour, day = timedelta(hours=1), timedelta(days=1)
        self.p = plant_visit(pg, REP_A, self.x, NOW - day, NOW - day + hour)
        self.q = plant_visit(pg, REP_A, self.x, NOW - day, NOW - day + hour, cancelled=True)
        self.f = plant_visit(pg, REP_A, self.x, NOW + day, NOW + day + hour)
        self.n1 = plant_note(pg, REP_A, self.x, "Notatka n1", self.p)
        self.n2 = plant_note(pg, MANAGER, self.x, "Notatka n2", self.p, by_manager=True)
        self.n3 = plant_note(pg, REP_A, self.x, "Notatka n3")
        self.action = plant_action(pg, self.n3, REP_A, REP_A, status=TO_DO)

    def reassign(self) -> None:
        moved(reassign(self.manager, [self.x], REP_B))


@pytest.fixture
def scene(crm: Crm, clock: FakeClock) -> Scene:
    built = Scene(crm, clock)
    built.reassign()
    return built


def changed_start() -> dict[str, object]:
    return change_body(("2026-11-11", "10:00"), ("2026-11-11", "11:00"))


def refused_writes(scene: Scene) -> dict[str, httpx.Response]:
    a, b = scene.rep_a, scene.rep_b
    return {
        "A changes P's start": edit(a, scene.p, changed_start()),
        "A cancels P": cancel(a, scene.p),
        "A creates a note on P": add_to_visit(a, scene.p, {"text": "Nowa notatka A"}),
        "A edits n1": edit_note(a, scene.n1, {"text": "Poprawka A"}),
        "A creates an action from n1": create(a, body(scene.n1, "Akcja A")),
        "B changes P": edit(b, scene.p, changed_start()),
        "B creates a note on P": add_to_visit(b, scene.p, {"text": "Nowa notatka B"}),
        "A changes the cancelled Q": edit(a, scene.q, changed_start()),
        "A cancels the cancelled Q": cancel(a, scene.q),
        "B cancels Q": cancel(b, scene.q),
    }


def test_k06_a_write_on_a_readable_but_retained_record_is_403_and_changes_nothing(
    scene: Scene,
) -> None:
    before = snapshot(scene.crm.pg)
    for name, response in refused_writes(scene).items():
        assert status_and_json(response) == NOT_PERMITTED, (name, response.text[:300])
    assert snapshot(scene.crm.pg) == before


def test_k06_a_write_on_a_record_the_caller_cannot_read_stays_missing(scene: Scene) -> None:
    before = snapshot(scene.crm.pg)
    assert status_and_json(edit_note(scene.rep_a, scene.n3, {"text": "Poprawka n3"})) == NOT_FOUND
    assert status_and_json(cancel(scene.rep_a, scene.f)) == NOT_FOUND
    assert snapshot(scene.crm.pg) == before


def test_k06_a_manager_writes_as_before(scene: Scene) -> None:
    edited = edit_note(scene.manager, scene.n2, {"text": "Poprawka kierownika"})
    assert edited.status_code == 200, edited.text[:300]
    closed = change(scene.manager, scene.action, DONE)
    assert closed.status_code == 200, closed.text[:300]


def test_k06_contrast_the_new_owner_writes_on_the_visit_it_owns(scene: Scene) -> None:
    b = scene.rep_b
    changed = edit(b, scene.f, change_body((F_DAY, "10:00"), (F_DAY, "11:00")))
    assert changed.status_code == 200, changed.text[:300]
    noted = add_to_visit(b, scene.f, {"text": "Notatka B na F"})
    assert noted.status_code == 201, noted.text[:300]


def test_k06_contrast_before_the_reassignment_a_cancels_p(crm: Crm, clock: FakeClock) -> None:
    scene = Scene(crm, clock)
    cancelled = cancel(scene.rep_a, scene.p)
    assert cancelled.status_code == 200, cancelled.text[:300]
    assert cancelled.json()["state"] == "cancelled"


def test_k06_edge_an_old_planted_visit_on_another_reps_customer_is_refused_403(
    crm: Crm, clock: FakeClock
) -> None:
    assert clock.at == NOW
    a = crm.login(REP_A, ["rep"])
    elsewhere = plant_customer(crm.pg, REP_B, "Gospodarstwo Gdzie Indziej")
    starts = NOW + timedelta(days=1)
    planted = plant_visit(crm.pg, REP_A, elsewhere, starts, starts + timedelta(hours=1))
    before = snapshot(crm.pg)
    assert status_and_json(cancel(a, planted)) == NOT_PERMITTED
    assert status_and_json(edit(a, planted, change_body((F_DAY, "10:00"), (F_DAY, "11:00")))) == (
        NOT_PERMITTED
    )
    assert status_and_json(add_to_visit(a, planted, {"text": "Notatka"})) == NOT_PERMITTED
    assert snapshot(crm.pg) == before


def test_k06_edge_a_caller_holding_rep_and_manager_writes_on_its_own_visit_as_before(
    crm: Crm, clock: FakeClock
) -> None:
    assert clock.at == NOW
    both = crm.login(REP_AND_MANAGER, ["rep", "manager"])
    elsewhere = plant_customer(crm.pg, REP_B, "Gospodarstwo Obce")
    starts = datetime(2026, 11, 13, 8, 0, tzinfo=UTC)
    planted = plant_visit(crm.pg, REP_AND_MANAGER, elsewhere, starts, starts + timedelta(hours=1))
    assert cancel(both, planted).status_code == 200
