"""EKO-3-09 K-04 (G-3 A, A-6 A, G-11 A; draft ADR-0003-C43): a caller holding `manager`, with or
without `rep`, is warned company-wide; each matched customer appears once, by identifier, with
the rules it matched and no field value of it, and the identifier opens that customer through
the by-id read under the same caller. The saved customer is never an entry.

Contrast: the same create sent by rep B, holding `rep` only and not X's owner, carries no
warning field and no trace of X.
"""

from typing import Any

import pytest

from tests.runtime.eko301.conftest import MANAGER, REP_A, REP_AND_MANAGER, REP_B, Crm
from tests.runtime.eko305.conftest import archive, edit, read, read_json
from tests.runtime.eko309.conftest import (
    NAME_AND_TOWN,
    PHONE,
    assert_unwarned,
    body,
    create,
    created,
    email,
    entries_by_id,
    phone,
    ruled,
)

pytestmark = pytest.mark.runtime

P = "+48601309401"
X_FIELDS = {
    "name": "Gospodarstwo Ukryte X",
    "street": "ul. Tajna 4",
    "postal_code": "58-300",
    "town": "Wałbrzych",
}


def x_body() -> dict[str, Any]:
    return {**X_FIELDS, "contacts": [phone(P, "Notatka X"), email("x-k04@farm.example.invalid")]}


def opens(crm: Crm, caller: Any, entries: dict[str, list[str]]) -> None:
    for identifier in entries:
        assert read_json(caller, identifier)["id"] == identifier


def no_field_value_of_x(text: str) -> None:
    for value in (*X_FIELDS.values(), "Notatka X", "x-k04@farm.example.invalid"):
        assert value not in text, value


def test_k04_a_manager_with_rep_creating_with_p_is_warned_about_rep_as_x(crm: Crm) -> None:
    rep_a, manager = crm.login(REP_A, ["rep"]), crm.login(REP_AND_MANAGER, ["rep", "manager"])
    x = created(rep_a, x_body())
    response = create(manager, body("Zapis Kierownika", "Legnica", phone(P)))
    assert response.status_code == 201, response.text[:300]
    found = entries_by_id(response)
    assert found == {x: [PHONE]}
    opens(crm, manager, found)
    assert response.json()["id"] not in found
    no_field_value_of_x(response.text)


def test_k04_contrast_rep_b_sending_the_same_create_gets_no_trace_of_x(crm: Crm) -> None:
    rep_a, rep_b = crm.login(REP_A, ["rep"]), crm.login(REP_B, ["rep"])
    x = created(rep_a, x_body())
    response = create(rep_b, body("Zapis Kierownika", "Legnica", phone(P)))
    assert_unwarned(response, 201)
    assert x not in response.text
    assert read(rep_b, x).status_code == 404


def test_k04_a_manager_only_caller_editing_rep_bs_customer_is_warned_the_same_way(
    crm: Crm,
) -> None:
    rep_a, rep_b = crm.login(REP_A, ["rep"]), crm.login(REP_B, ["rep"])
    manager = crm.login(MANAGER, ["manager"])
    x = created(rep_a, x_body())
    z = created(rep_b, body("Gospodarstwo Zet", "Świdnica", phone("+48601309402")))
    response = edit(manager, z, body("Gospodarstwo Zet", "Świdnica", phone(P)))
    assert response.status_code == 200, response.text[:300]
    found = entries_by_id(response)
    assert found == {x: [PHONE]}
    opens(crm, manager, found)
    no_field_value_of_x(response.text)


def test_k04_two_matched_customers_are_two_entries_with_their_rules(crm: Crm) -> None:
    rep_a, rep_b = crm.login(REP_A, ["rep"]), crm.login(REP_B, ["rep"])
    manager = crm.login(REP_AND_MANAGER, ["rep", "manager"])
    x = created(rep_a, x_body())
    w = created(rep_b, body("Gospodarstwo Wu", "Jawor", phone("+48601309403")))
    response = create(manager, body("Gospodarstwo Wu", "Jawor", phone(P)))
    found = entries_by_id(response)
    assert found == {x: [PHONE], w: [NAME_AND_TOWN]}
    opens(crm, manager, found)


def test_k04_a_customer_matching_on_phone_and_name_is_one_entry_listing_both(crm: Crm) -> None:
    rep_a = crm.login(REP_A, ["rep"])
    manager = crm.login(REP_AND_MANAGER, ["rep", "manager"])
    x = created(rep_a, x_body())
    response = create(manager, body(X_FIELDS["name"], X_FIELDS["town"], phone(P)))
    assert entries_by_id(response) == {x: ruled(PHONE, NAME_AND_TOWN)}


def test_k04_edge_an_archived_x_is_an_entry_and_opens(crm: Crm) -> None:
    rep_a = crm.login(REP_A, ["rep"])
    manager = crm.login(REP_AND_MANAGER, ["rep", "manager"])
    x = created(rep_a, x_body())
    assert archive(rep_a, x).status_code == 200
    response = create(manager, body("Zapis Kierownika", "Legnica", phone(P)))
    found = entries_by_id(response)
    assert found == {x: [PHONE]}
    assert read_json(manager, x)["archived"] is True


def test_k04_edge_many_matches_across_reps_are_all_listed(crm: Crm) -> None:
    rep_a, rep_b = crm.login(REP_A, ["rep"]), crm.login(REP_B, ["rep"])
    manager = crm.login(REP_AND_MANAGER, ["rep", "manager"])
    holders = {
        created(rep_a if index % 2 else rep_b, body(f"Posiadacz {index}", None, phone(P)))
        for index in range(12)
    }
    response = create(manager, body("Zapis Kierownika", "Legnica", phone(P)))
    found = entries_by_id(response)
    assert set(found) == holders
    opens(crm, manager, found)
