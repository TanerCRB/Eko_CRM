"""EKO-3-09 K-03 (PRH-4, ACC-8; ADR-0003-C35 restated, C36; draft C43; A-2 A, G-8 A): a rep's
answer to a create or an edit depends only on the rep's own customers.

Each case builds two worlds from no customers, differing in one stored value of rep A's X only:
X holds P in one and P' in the other. Rep B's same save is compared across them in status, body
and headers but `Eko-Correlation-Id`, after each identifier of a customer rep B owns (the saved
customer, Y) is replaced by its role name; any other identifier in the body fails. Nothing in a
case passes through a wider boundary first: no NIP, edits of rep B's own customers, valid bodies.

Contrast: rep A, X's owner, making the same save is warned; only the caller changes.
"""

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

import httpx
import pytest

from tests.runtime.eko201.conftest import Browser
from tests.runtime.eko301.conftest import REP_A, REP_B, Crm
from tests.runtime.eko305.conftest import archive
from tests.runtime.eko309.conftest import (
    EMAIL,
    NAME_AND_TOWN,
    PHONE,
    assert_unwarned,
    body,
    created,
    email,
    empty_customers,
    entries_by_id,
    masked,
    owner_of,
    phone,
    save,
)

pytestmark = pytest.mark.runtime

REP_C = "5a1e0309-0000-4000-8000-00000000000c"
P = {PHONE: "+48601309301", EMAIL: "p-k03@farm.example.invalid", NAME_AND_TOWN: "Kłodzko"}
P_PRIME = {PHONE: "+48601309302", EMAIL: "q-k03@farm.example.invalid", NAME_AND_TOWN: "Kłodzk"}
SHARED_NAME = "Gospodarstwo Wspólne"


def holding(rule: str, value: str, name: str) -> dict[str, Any]:
    """A customer holding `value` for `rule`; for the name rule, `value` is the town."""
    if rule == PHONE:
        return body(name, "Nysa", phone(value))
    if rule == EMAIL:
        return body(name, "Nysa", email(value))
    return body(SHARED_NAME, value, phone("+48601309399"))


def sent(rule: str) -> dict[str, Any]:
    """Rep B's save, sending P."""
    if rule == PHONE:
        return body("Zapis B", "Brzeg", phone(P[PHONE], "Pan B"))
    if rule == EMAIL:
        return body("Zapis B", "Brzeg", email(P[EMAIL]))
    return body(SHARED_NAME, P[NAME_AND_TOWN], phone("+48601309398"))


@dataclass
class Callers:
    rep_a: Browser
    rep_b: Browser
    rep_c: Browser


@pytest.fixture
def callers(crm: Crm) -> Callers:
    return Callers(crm.login(REP_A, ["rep"]), crm.login(REP_B, ["rep"]), crm.login(REP_C, ["rep"]))


def world(
    crm: Crm,
    callers: Callers,
    operation: str,
    rule: str,
    x_value: str,
    extra: Callable[[Callers], dict[str, str]] | None = None,
) -> tuple[tuple[int, bytes, list[Any]], httpx.Response]:
    """From no customers: X of rep A holding `x_value`, whatever `extra` stores (returning the
    role names of rep B's own customers it made), then rep B's save of P."""
    empty_customers(crm.pg)
    created(callers.rep_a, holding(rule, x_value, "Gospodarstwo X"))
    own = {} if extra is None else extra(callers)
    target = None
    if operation == "edit":
        target = created(callers.rep_b, body("Zapis B przed", "Prudnik", phone("+48601309397")))
    response = save(callers.rep_b, operation, sent(rule), target)
    assert response.status_code in (200, 201), response.text[:300]
    saved = response.json()["id"]
    assert owner_of(crm, saved) == REP_B
    for identifier in own:
        assert owner_of(crm, identifier) == REP_B, "a replaced identifier is not rep B's"
    return masked(response, {saved: "SAVED", **own}), response


CASES = [(r, o) for r in (PHONE, EMAIL, NAME_AND_TOWN) for o in ("create", "edit")]


@pytest.mark.parametrize(("rule", "operation"), CASES)
def test_k03_a_reps_save_matching_only_another_reps_customer_is_the_unmatched_answer(
    crm: Crm, callers: Callers, rule: str, operation: str
) -> None:
    matched, response = world(crm, callers, operation, rule, P[rule])
    unmatched, _ = world(crm, callers, operation, rule, P_PRIME[rule])
    assert matched == unmatched
    assert_unwarned(response, 200 if operation == "edit" else 201)


@pytest.mark.parametrize(("rule", "operation"), CASES)
def test_k03_contrast_x_owner_making_the_same_save_is_warned(
    crm: Crm, callers: Callers, rule: str, operation: str
) -> None:
    empty_customers(crm.pg)
    x = created(callers.rep_a, holding(rule, P[rule], "Gospodarstwo X"))
    target = None
    if operation == "edit":
        target = created(callers.rep_a, body("Zapis A przed", "Prudnik", phone("+48601309397")))
    response = save(callers.rep_a, operation, sent(rule), target)
    assert entries_by_id(response) == {x: [rule]}


@pytest.mark.parametrize(("rule", "operation"), CASES)
def test_k03_b_a_reps_own_match_is_answered_alike_whether_another_reps_also_matches(
    crm: Crm, callers: Callers, rule: str, operation: str
) -> None:
    def own_y(found: Callers) -> dict[str, str]:
        return {created(found.rep_b, holding(rule, P[rule], "Gospodarstwo Y")): "Y"}

    both, response = world(crm, callers, operation, rule, P[rule], own_y)
    [y] = list(entries_by_id(response))
    assert entries_by_id(response) == {y: [rule]}
    assert owner_of(crm, y) == REP_B
    only_own, _ = world(crm, callers, operation, rule, P_PRIME[rule], own_y)
    assert both == only_own


def test_k03_c_a_reps_warning_lists_its_own_rule_only_never_one_matched_out_of_scope(
    crm: Crm, callers: Callers
) -> None:
    empty_customers(crm.pg)
    created(callers.rep_a, body("Gospodarstwo X", "Nysa", email(P[EMAIL])))
    y = created(callers.rep_b, body("Gospodarstwo Y", "Nysa", phone(P[PHONE])))
    response = save(
        callers.rep_b, "create", body("Zapis B", "Brzeg", phone(P[PHONE]), email(P[EMAIL])), None
    )
    assert entries_by_id(response) == {y: [PHONE]}
    masked(response, {response.json()["id"]: "SAVED", y: "Y"})


def test_k03_edge_an_archived_x_of_another_rep_leaves_no_trace(crm: Crm, callers: Callers) -> None:
    def archived(found: Callers) -> dict[str, str]:
        [(x,)] = crm.pg.rows("SELECT id::text FROM customer")
        assert archive(found.rep_a, str(x)).status_code == 200
        return {}

    matched, _ = world(crm, callers, "create", PHONE, P[PHONE], archived)
    unmatched, _ = world(crm, callers, "create", PHONE, P_PRIME[PHONE], archived)
    assert matched == unmatched


def test_k03_edge_rep_bs_own_archived_match_is_named_and_nothing_else(
    crm: Crm, callers: Callers
) -> None:
    def own_archived_y(found: Callers) -> dict[str, str]:
        y = created(found.rep_b, holding(PHONE, P[PHONE], "Gospodarstwo Y"))
        assert archive(found.rep_b, y).status_code == 200
        return {y: "Y"}

    both, response = world(crm, callers, "create", PHONE, P[PHONE], own_archived_y)
    only_own, _ = world(crm, callers, "create", PHONE, P_PRIME[PHONE], own_archived_y)
    assert both == only_own
    assert len(entries_by_id(response)) == 1


def test_k03_edge_two_other_reps_customers_matching_leave_no_trace(
    crm: Crm, callers: Callers
) -> None:
    def rep_c_holds(value: str) -> Callable[[Callers], dict[str, str]]:
        def stored(found: Callers) -> dict[str, str]:
            created(found.rep_c, holding(PHONE, value, "Gospodarstwo W"))
            return {}

        return stored

    matched, _ = world(crm, callers, "create", PHONE, P[PHONE], rep_c_holds(P[PHONE]))
    unmatched, _ = world(crm, callers, "create", PHONE, P_PRIME[PHONE], rep_c_holds(P_PRIME[PHONE]))
    assert matched == unmatched
