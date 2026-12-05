"""EKO-4-02 K-04 (ACC-5, ACC-4, ACC-8; the ADR-0003 addendum of 2026-11-28, ADR-0003-C44; G-4 A,
A-1 A, A-2 A): only the visit's owner changes it, judged on the visit's own `owner_subject`; anyone
else learns nothing about the visit. Since EKO-3-07 (C44 restated, G-10 A) a rep also needs to own
the visit's customer, and a rep that can read the visit but may not change it gets 403.

Every operation is walked: the edit (move), the reschedule and the cancel ("did not happen" and
the delete prompt's cancel are the same call; A-6). A visit of rep A on a customer rep B owns, and
a visit of the manager-only subject, are planted through SQL: no operation can make either.
Runtime, on real PostgreSQL and the OIDC stub; every value is synthetic.
"""

import uuid
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any

import httpx
import pytest

from tests.runtime.eko201.conftest import Browser, FakeClock
from tests.runtime.eko301.conftest import (
    ADMINISTRATOR,
    MANAGER,
    REP_A,
    REP_AND_MANAGER,
    REP_B,
    ROLE_LESS,
    Crm,
)
from tests.runtime.eko401.conftest import (
    NOT_FOUND,
    NOT_PERMITTED,
    answer,
    customer,
    planned_id,
    plant_visit,
    raw_visit_row,
    status_and_json,
    stored_visit,
    visit_body,
)
from tests.runtime.eko402.conftest import DAY, cancel, change_body, edit, ok, reschedule, times_body

pytestmark = pytest.mark.runtime

# 10:00 to 11:00 Warsaw on DAY, as instants.
STARTS_AT = datetime(2026, 11, 30, 9, 0, tzinfo=UTC)
ENDS_AT = datetime(2026, 11, 30, 10, 0, tzinfo=UTC)
NEW = ((DAY, "12:00"), (DAY, "13:00"))

Operation = Callable[[Browser, str], httpx.Response]
OPERATIONS: dict[str, Operation] = {
    "edit": lambda b, v: edit(b, v, change_body(*NEW)),
    "reschedule": lambda b, v: reschedule(b, v, times_body(*NEW)),
    "cancel": cancel,
}


class Scene:
    """Rep A's Planned, Held and cancelled visits, the clock between them."""

    def __init__(self, crm: Crm) -> None:
        self.crm = crm
        self.clock = FakeClock(datetime(2026, 11, 30, 8, 0, tzinfo=UTC))
        crm.app.state.clock = self.clock
        self.rep_a: Browser = crm.login(REP_A, ["rep"])
        self.rep_b: Browser = crm.login(REP_B, ["rep"])
        self.of_a = customer(self.rep_a, "Gospodarstwo K04 A")
        self.planned = planned_id(self.rep_a, visit_body(self.of_a, (DAY, "15:00"), (DAY, "16:00")))
        self.held = planned_id(self.rep_a, visit_body(self.of_a, (DAY, "07:00"), (DAY, "08:00")))
        self.cancelled = planned_id(self.rep_a, visit_body(self.of_a))
        ok(cancel(self.rep_a, self.cancelled))
        # 07:00 to 08:00 Warsaw ends 07:00Z: Held from 07:00Z on; the others still Planned.
        self.clock.at = datetime(2026, 11, 30, 7, 30, tzinfo=UTC)

    def raw(self, visit_id: str) -> str:
        return raw_visit_row(self.crm.pg, visit_id)


@pytest.fixture
def scene(crm: Crm) -> Scene:
    return Scene(crm)


@pytest.mark.parametrize("operation", sorted(OPERATIONS))
@pytest.mark.parametrize("state", ["planned", "held", "cancelled"])
def test_k04_another_reps_visit_is_answered_as_a_missing_one_whatever_its_state(
    scene: Scene, operation: str, state: str
) -> None:
    send = OPERATIONS[operation]
    visit_id = getattr(scene, state)
    before = scene.raw(visit_id)
    foreign = send(scene.rep_b, visit_id)
    nowhere = send(scene.rep_b, str(uuid.uuid4()))
    assert answer(foreign) == answer(nowhere)
    assert status_and_json(foreign) == NOT_FOUND
    assert scene.raw(visit_id) == before


@pytest.mark.parametrize("operation", sorted(OPERATIONS))
def test_k04_contrast_the_owner_making_the_same_request_succeeds(
    scene: Scene, operation: str
) -> None:
    assert OPERATIONS[operation](scene.rep_a, scene.planned).status_code == 200


@pytest.mark.parametrize("operation", sorted(OPERATIONS))
def test_k04_a_manager_only_caller_is_refused_even_on_its_own_planted_visit(
    crm: Crm, operation: str
) -> None:
    manager = crm.login(MANAGER, ["manager"])
    rep_a = crm.login(REP_A, ["rep"])
    own = plant_visit(crm.pg, MANAGER, customer(rep_a, "Gospodarstwo K04 M"), STARTS_AT, ENDS_AT)
    before = raw_visit_row(crm.pg, own)
    assert status_and_json(OPERATIONS[operation](manager, own)) == NOT_PERMITTED
    assert raw_visit_row(crm.pg, own) == before
    # Contrast: the same subject with `rep` added, one role changed, changes the same visit.
    with_rep = crm.login(MANAGER, ["manager", "rep"])
    assert OPERATIONS[operation](with_rep, own).status_code == 200
    assert raw_visit_row(crm.pg, own) != before


@pytest.mark.parametrize("operation", sorted(OPERATIONS))
def test_k04_a_manager_only_caller_is_refused_on_a_missing_visit_before_the_scope(
    crm: Crm, operation: str
) -> None:
    manager = crm.login(MANAGER, ["manager"])
    assert status_and_json(OPERATIONS[operation](manager, str(uuid.uuid4()))) == NOT_PERMITTED


@pytest.mark.parametrize("operation", sorted(OPERATIONS))
@pytest.mark.parametrize("state", ["planned", "held", "cancelled"])
def test_k04_a_rep_and_manager_caller_is_not_permitted_on_another_reps_visit(
    scene: Scene, operation: str, state: str
) -> None:
    both = scene.crm.login(REP_AND_MANAGER, ["rep", "manager"])
    visit_id = getattr(scene, state)
    before = scene.raw(visit_id)
    assert status_and_json(OPERATIONS[operation](both, visit_id)) == NOT_PERMITTED
    assert scene.raw(visit_id) == before
    # Contrast: a visit that exists nowhere is still the missing one for this caller.
    assert status_and_json(OPERATIONS[operation](both, str(uuid.uuid4()))) == NOT_FOUND


@pytest.mark.parametrize("operation", sorted(OPERATIONS))
def test_k04_contrast_a_rep_and_manager_caller_changes_its_own_visit(
    crm: Crm, operation: str
) -> None:
    crm.app.state.clock = FakeClock(datetime(2026, 11, 30, 7, 0, tzinfo=UTC))
    both = crm.login(REP_AND_MANAGER, ["rep", "manager"])
    own = planned_id(both, visit_body(customer(both, "Gospodarstwo K04 RM")))
    assert OPERATIONS[operation](both, own).status_code == 200
    assert stored_visit(crm.pg, own)["owner_subject"] == REP_AND_MANAGER


@pytest.mark.parametrize("operation", sorted(OPERATIONS))
def test_k04_a_visit_on_another_reps_customer_is_changed_by_neither_rep(
    crm: Crm, operation: str
) -> None:
    """ADR-0003-C44 as restated by EKO-3-07 (G-10 A, G-11 A): a rep changes a visit only when it
    owns both the visit and its customer. Both reps can read the planted visit, so both are 403."""
    crm.app.state.clock = FakeClock(datetime(2026, 11, 30, 7, 0, tzinfo=UTC))
    rep_a, rep_b = crm.login(REP_A, ["rep"]), crm.login(REP_B, ["rep"])
    of_b = customer(rep_b, "Gospodarstwo K04 B")
    planted = plant_visit(crm.pg, REP_A, of_b, STARTS_AT, ENDS_AT)
    before = raw_visit_row(crm.pg, planted)
    # Rep B owns the customer, not the visit: it reads the visit (G-11 A) and may not change it.
    assert status_and_json(OPERATIONS[operation](rep_b, planted)) == NOT_PERMITTED
    assert raw_visit_row(crm.pg, planted) == before
    # Rep A owns the visit, not the customer: it reads the visit and may not change it (G-10 A).
    assert status_and_json(OPERATIONS[operation](rep_a, planted)) == NOT_PERMITTED
    assert raw_visit_row(crm.pg, planted) == before
    row = stored_visit(crm.pg, planted)
    assert (row["id"], row["customer_id"], row["owner_subject"]) == (planted, of_b, REP_A)


def test_k04_the_planted_customer_is_one_rep_a_does_not_own(crm: Crm) -> None:
    """Non-vacuity of the case above: rep A cannot read the planted visit's customer."""
    rep_a, rep_b = crm.login(REP_A, ["rep"]), crm.login(REP_B, ["rep"])
    of_b = customer(rep_b, "Gospodarstwo K04 B")
    assert rep_a.send("GET", f"/api/customers/{of_b}").status_code == 404


@pytest.mark.parametrize("operation", sorted(OPERATIONS))
@pytest.mark.parametrize(
    "subject,roles",
    [(ADMINISTRATOR, ["administrator"]), (ROLE_LESS, [])],
    ids=["administrator", "role-less"],
)
def test_k04_administrator_and_role_less_callers_are_refused(
    scene: Scene, operation: str, subject: str, roles: list[Any]
) -> None:
    caller = scene.crm.login(subject, roles)
    before = scene.raw(scene.planned)
    assert status_and_json(OPERATIONS[operation](caller, scene.planned)) == NOT_PERMITTED
    assert scene.raw(scene.planned) == before


@pytest.mark.parametrize("operation", sorted(OPERATIONS))
def test_k04_a_request_with_no_session_is_401(scene: Scene, operation: str) -> None:
    anonymous = scene.crm.open_browser(scene.crm.app)
    before = scene.raw(scene.planned)
    assert OPERATIONS[operation](anonymous, scene.planned).status_code == 401
    assert scene.raw(scene.planned) == before


@pytest.mark.parametrize("operation", ["edit", "reschedule"])
def test_k04_edge_an_invalid_body_gets_the_same_422_whoever_owns_the_visit(
    scene: Scene, operation: str
) -> None:
    send = edit if operation == "edit" else reschedule
    bad = times_body((DAY, "12:00"), (DAY, "11:00"))
    own = send(scene.rep_a, scene.planned, bad)
    foreign = send(scene.rep_b, scene.planned, bad)
    nowhere = send(scene.rep_b, str(uuid.uuid4()), bad)
    manager = send(scene.crm.login(MANAGER, ["manager"]), scene.planned, bad)
    assert own.status_code == 422, own.text
    assert answer(foreign) == answer(own) == answer(nowhere) == answer(manager)


@pytest.mark.parametrize("operation", sorted(OPERATIONS))
def test_k04_edge_a_malformed_identifier_is_a_422(scene: Scene, operation: str) -> None:
    assert OPERATIONS[operation](scene.rep_b, "not-a-uuid").status_code == 422
