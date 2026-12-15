"""EKO-5-04 K-05 (VIS-11; the EKO-5-04 addendum's ADR-0003-C57, ADR-0003-C44; Q-A3 A, Q-A4 A): no
caller other than the visit's owner is prompted for it or can decide it. The decisive caller is M,
holding `rep` and `manager`, who reads rep A's Awaiting-decision visit V: the prompt read answers
M its own visit W only, and M's decisions on V answer 403 `not permitted` with nothing changed.
Rep B gets the missing visit's 404; `manager`-only, administrator-only and role-less callers 403.
Contrast: M deciding W, its own, succeeds.

Runtime, on real PostgreSQL 18, the OIDC stub and the Google test double; every value is synthetic.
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
)
from tests.runtime.eko502.conftest import Mirror, make_customer, read
from tests.runtime.eko504.conftest import (
    NOT_FOUND,
    NOT_PERMITTED,
    PROMPT,
    after_the_end,
    answer,
    decide_cancel,
    decide_reschedule,
    deleted_in_google,
    drain,
    linked,
    prompt,
    prompted_ids,
    stored,
)

pytestmark = pytest.mark.runtime

GRANT_A = "rt-k05-504-a"
GRANT_M = "rt-k05-504-m"


class Scene:
    """Rep A's visit V and M's (rep and manager) visit W, both Awaiting decision."""

    def __init__(self, mirror: Mirror) -> None:
        self.mirror = mirror
        self.rep_a = linked(mirror, REP_A, ["rep"], GRANT_A)
        self.m = linked(mirror, REP_AND_MANAGER, ["rep", "manager"], GRANT_M)
        self.v, _ = deleted_in_google(mirror, self.rep_a, GRANT_A)
        self.w, _ = deleted_in_google(
            mirror, self.m, GRANT_M, start=("2026-11-29", "10:00"), end=("2026-11-29", "11:00")
        )


@pytest.fixture
def scene(mirror: Mirror) -> Scene:
    return Scene(mirror)


def test_eko504_k05_the_prompt_answers_each_owner_its_own_visit_only(scene: Scene) -> None:
    # M reads V (it holds `manager`), so only the owner condition keeps V out of its prompt.
    assert read(scene.m, scene.v)["state"] == "awaiting_decision"

    assert prompted_ids(scene.m) == [scene.w]
    assert prompted_ids(scene.rep_a) == [scene.v]
    items = prompt(scene.rep_a).json()["items"]
    assert items[0]["state"] == "awaiting_decision"
    assert items[0]["customer"]["name"] is not None


def test_eko504_k05_a_rep_and_manager_deciding_anothers_visit_is_403_and_changes_nothing(
    scene: Scene,
) -> None:
    before = stored(scene.mirror.pg, scene.v)

    assert answer(decide_reschedule(scene.m, scene.v)) == NOT_PERMITTED
    assert answer(decide_cancel(scene.m, scene.v)) == NOT_PERMITTED
    drain(scene.mirror)

    assert stored(scene.mirror.pg, scene.v) == before
    assert scene.mirror.calendar.writes() == []
    assert read(scene.rep_a, scene.v)["state"] == "awaiting_decision"


def test_eko504_k05_contrast_a_rep_and_manager_decides_its_own_visit(scene: Scene) -> None:
    rescheduled = decide_reschedule(scene.m, scene.w)

    assert rescheduled.status_code == 200, rescheduled.text[:300]
    assert rescheduled.json()["state"] == "planned"
    assert prompted_ids(scene.m) == []


REFUSED: dict[str, tuple[str, list[str], tuple[int, Any]]] = {
    "another-rep": (REP_B, ["rep"], NOT_FOUND),
    "manager-only": (MANAGER, ["manager"], NOT_PERMITTED),
    "administrator-only": (ADMINISTRATOR, ["administrator"], NOT_PERMITTED),
    "role-less": (ROLE_LESS, [], NOT_PERMITTED),
}


@pytest.mark.parametrize("caller", sorted(REFUSED))
def test_eko504_k05_no_other_caller_decides_or_is_prompted(scene: Scene, caller: str) -> None:
    subject, roles, refusal = REFUSED[caller]
    browser = scene.mirror.login(subject, roles)
    before = {visit: stored(scene.mirror.pg, visit) for visit in (scene.v, scene.w)}

    assert answer(decide_reschedule(browser, scene.v)) == refusal
    assert answer(decide_cancel(browser, scene.v)) == refusal
    if caller == "another-rep":
        assert prompted_ids(browser) == []
    else:
        assert answer(prompt(browser)) == NOT_PERMITTED
    drain(scene.mirror)

    assert {visit: stored(scene.mirror.pg, visit) for visit in (scene.v, scene.w)} == before
    assert scene.mirror.calendar.writes() == []


def test_eko504_k05_another_reps_answer_equals_a_visit_that_exists_nowhere(scene: Scene) -> None:
    rep_b = scene.mirror.login(REP_B, ["rep"])
    nowhere = "5a1e0504-0000-4000-8000-00000000dead"

    assert answer(decide_reschedule(rep_b, scene.v)) == NOT_FOUND
    assert answer(decide_reschedule(rep_b, nowhere)) == NOT_FOUND
    assert answer(decide_cancel(rep_b, scene.v)) == NOT_FOUND
    assert answer(decide_cancel(rep_b, nowhere)) == NOT_FOUND


def test_eko504_k05_a_request_value_naming_an_owner_or_a_state_changes_no_answer(
    scene: Scene,
) -> None:
    plain = answer(prompt(scene.m))
    assert plain == (200, {"items": [read(scene.m, scene.w)]})

    for params in ({"owner": REP_A}, {"subject": REP_A}, {"state": "awaiting_decision"}):
        assert answer(scene.m.send("GET", PROMPT, params=params)) == plain


def test_eko504_k05_a_rep_holding_administrator_too_is_prompted_as_a_rep(mirror: Mirror) -> None:
    rep = linked(mirror, REP_A, ["rep", "administrator"], GRANT_A)
    visit_id, _ = deleted_in_google(mirror, rep, GRANT_A)

    assert prompted_ids(rep) == [visit_id]


def test_eko504_k05_a_visit_of_a_customer_reassigned_away_after_its_end_is_not_prompted(
    mirror: Mirror,
) -> None:
    """Q-A4 A: the prompt read selects exactly what the decision may write."""
    rep_a = linked(mirror, REP_A, ["rep"], GRANT_A)
    mirror.login(REP_B, ["rep"])
    customer_id = make_customer(rep_a)
    visit_id, _ = deleted_in_google(mirror, rep_a, GRANT_A, customer_id)
    assert prompted_ids(rep_a) == [visit_id]
    # After the visit's end, so the reassignment leaves it with A (G-10 A).
    rep_a = after_the_end(mirror, REP_A, ["rep"])
    manager: Browser = mirror.login(MANAGER, ["manager"])
    moved = manager.send(
        "POST", "/api/customers/reassign", json={"customer_ids": [customer_id], "target": REP_B}
    )
    assert moved.status_code == 204, moved.text[:300]

    assert prompted_ids(rep_a) == []
    assert read(rep_a, visit_id)["state"] == "awaiting_decision"
    assert answer(decide_cancel(rep_a, visit_id)) == NOT_PERMITTED
