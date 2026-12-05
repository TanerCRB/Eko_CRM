"""EKO-3-07 K-01 (ACC-5, ACC-8; the accepted draft's section 1, restating ADR-0003-C41 and C37):
only a caller holding `manager` reassigns, single or bulk, and every other caller is refused
403 `not permitted` before its body is read, with one answer whatever the body names, and nothing
changes.

The app-wide gate admits a rep to CRM operations, so for a rep the operation's own manager check is
the only guard. Every refusal is compared byte-wise (headers but `Eko-Correlation-Id`) with the
rep's refusal of a request naming its own customer, and every owned table, the copy and the
transfer storage are compared before and after. Runtime, on real PostgreSQL and the OIDC stub;
every value is synthetic.
"""

from typing import Any

import pytest

from tests.runtime.eko201.conftest import Browser
from tests.runtime.eko301.conftest import (
    ADMINISTRATOR,
    MANAGER,
    REP_A,
    REP_AND_MANAGER,
    REP_B,
    ROLE_LESS,
    Crm,
)
from tests.runtime.eko307.conftest import (
    NOT_PERMITTED,
    NOWHERE,
    REASSIGN,
    answer,
    moved,
    owners,
    plant_customer,
    reassign,
    reassign_raw,
    snapshot,
    status_and_json,
)

pytestmark = pytest.mark.runtime


class Scene:
    """Rep A's customer X and rep B's customer V; A, B and the manager have logged in, so the
    copies of A and B record `rep` and the manager's does not."""

    def __init__(self, crm: Crm) -> None:
        self.crm = crm
        self.rep_a: Browser = crm.login(REP_A, ["rep"])
        self.rep_b: Browser = crm.login(REP_B, ["rep"])
        self.manager: Browser = crm.login(MANAGER, ["manager"])
        self.x = plant_customer(crm.pg, REP_A, "Gospodarstwo K01 X")
        self.v = plant_customer(crm.pg, REP_B, "Gospodarstwo K01 V")


@pytest.fixture
def scene(crm: Crm) -> Scene:
    return Scene(crm)


def bodies(scene: Scene) -> dict[str, Any]:
    """Every body K-01 names, keyed by what it names."""
    return {
        "own customer": {"customer_ids": [scene.x], "target": REP_B},
        "another rep's customer": {"customer_ids": [scene.v], "target": REP_A},
        "an identifier that exists nowhere": {"customer_ids": [NOWHERE], "target": REP_B},
        "a malformed identifier": {"customer_ids": ["nie-uuid"], "target": REP_B},
        "an empty list": {"customer_ids": [], "target": REP_B},
        "501 identifiers": {"customer_ids": [NOWHERE] * 501, "target": REP_B},
        "a target that is not a rep": {"customer_ids": [scene.x], "target": MANAGER},
        "its own customer to itself": {"customer_ids": [scene.x], "target": REP_A},
        "its own and another rep's customer": {"customer_ids": [scene.x, scene.v], "target": REP_B},
    }


def test_k01_a_rep_is_refused_with_one_answer_whatever_the_body_names(scene: Scene) -> None:
    before = snapshot(scene.crm.pg)
    answers = {name: reassign_raw(scene.rep_a, body) for name, body in bodies(scene).items()}
    first = answers["own customer"]
    assert status_and_json(first) == NOT_PERMITTED
    for name, response in answers.items():
        assert answer(response) == answer(first), name
    assert snapshot(scene.crm.pg) == before


def test_k01_a_rep_is_refused_before_a_body_that_is_not_even_json(scene: Scene) -> None:
    before = snapshot(scene.crm.pg)
    broken = scene.rep_a.send(
        "POST", REASSIGN, content=b"{not json", headers={"content-type": "application/json"}
    )
    own = reassign(scene.rep_a, [scene.x], REP_B)
    assert answer(broken) == answer(own)
    assert status_and_json(own) == NOT_PERMITTED
    assert snapshot(scene.crm.pg) == before


@pytest.mark.parametrize(
    ("subject", "roles"),
    [(ADMINISTRATOR, ["administrator"]), (ROLE_LESS, [])],
    ids=["administrator-only", "role-less"],
)
def test_k01_an_administrator_only_and_a_role_less_caller_get_the_same_403(
    scene: Scene, subject: str, roles: list[str]
) -> None:
    caller = scene.crm.login(subject, roles)
    before = snapshot(scene.crm.pg)
    expected = answer(reassign(scene.rep_a, [scene.x], REP_B))
    for name, body in bodies(scene).items():
        assert answer(reassign_raw(caller, body)) == expected, name
    assert snapshot(scene.crm.pg) == before


def test_k01_an_unauthenticated_request_gets_401(scene: Scene) -> None:
    before = snapshot(scene.crm.pg)
    anonymous = scene.crm.open_browser(scene.crm.app)
    response = reassign(anonymous, [scene.x], REP_B)
    assert response.status_code == 401
    assert snapshot(scene.crm.pg) == before


@pytest.mark.parametrize(
    ("subject", "roles"),
    [(MANAGER, ["manager"]), (REP_AND_MANAGER, ["rep", "manager"])],
    ids=["manager", "rep-and-manager"],
)
def test_k01_contrast_a_manager_reassigns_the_same_request(
    scene: Scene, subject: str, roles: list[str]
) -> None:
    caller = scene.crm.login(subject, roles)
    moved(reassign(caller, [scene.x], REP_B))
    assert owners(scene.crm.pg, "customer")[scene.x] == REP_B


def test_k01_contrast_the_same_malformed_body_by_a_manager_is_422(scene: Scene) -> None:
    before = snapshot(scene.crm.pg)
    body = bodies(scene)["a malformed identifier"]
    assert reassign_raw(scene.rep_a, body).status_code == 403
    assert reassign_raw(scene.manager, body).status_code == 422
    assert snapshot(scene.crm.pg) == before


def test_k01_edge_a_bulk_list_is_refused_to_a_rep_as_a_single_one_is(scene: Scene) -> None:
    before = snapshot(scene.crm.pg)
    single = reassign(scene.rep_a, [scene.x], REP_B)
    bulk = reassign(scene.rep_a, [scene.x, scene.v], REP_B)
    assert answer(bulk) == answer(single)
    assert status_and_json(bulk) == NOT_PERMITTED
    assert snapshot(scene.crm.pg) == before


def test_k01_edge_a_managers_copy_rewritten_to_rep_changes_no_right(scene: Scene) -> None:
    scene.crm.pg.rows(
        "UPDATE staff_display_name SET is_rep = true WHERE subject = %s RETURNING subject",
        (MANAGER,),
    )
    moved(reassign(scene.manager, [scene.x], REP_B))
    assert owners(scene.crm.pg, "customer")[scene.x] == REP_B


def test_k01_edge_a_reps_copy_rewritten_to_no_rep_still_refuses_it(scene: Scene) -> None:
    scene.crm.pg.rows(
        "UPDATE staff_display_name SET is_rep = false WHERE subject = %s RETURNING subject",
        (REP_A,),
    )
    before = snapshot(scene.crm.pg)
    assert status_and_json(reassign(scene.rep_a, [scene.x], REP_B)) == NOT_PERMITTED
    assert snapshot(scene.crm.pg) == before
