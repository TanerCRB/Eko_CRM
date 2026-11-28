"""EKO-3-09 K-01 (CUS-7; gate 1 A-5 A, G-1 A, G-11 A): a create or an edit matching another
customer in the caller's scope, by phone, by e-mail, or by name in the same town, is saved
exactly as an unmatched one: the same success status, the fields and contacts sent stored and
read back by identifier, and the same body plus one top-level `likely_duplicates` field. With
nothing in the scope matching, that field is absent, never `null` and never empty.

Rep A owns X, which holds the value. Rep A creates C, or edits its own Y, sending X's value and
no NIP. Contrast: the same request with the value changed by one character.
"""

from typing import Any

import pytest

from tests.runtime.eko301.conftest import REP_A, Crm
from tests.runtime.eko305.conftest import archive, read_json, seeded_customer
from tests.runtime.eko306.conftest import Seeder
from tests.runtime.eko309.conftest import (
    EMAIL,
    FIELD,
    NAME_AND_TOWN,
    PHONE,
    SUCCESS,
    assert_unwarned,
    body,
    created,
    email,
    entries_by_id,
    phone,
    ruled,
    save,
    stored_once,
    without_warning,
)

pytestmark = pytest.mark.runtime

X_PHONE, X_EMAIL = "+48601309101", "x-k01@farm.example.invalid"
X_NAME, X_TOWN = "Gospodarstwo Iksińskie", "Kraków"


def x_body() -> dict[str, Any]:
    return body(X_NAME, X_TOWN, phone(X_PHONE), email(X_EMAIL), street="ul. Polna 1")


# Each rule: the request sending X's value, and the near miss changing one character of it.
def matching(rule: str, near_miss: bool = False) -> dict[str, Any]:
    if rule == PHONE:
        value = "+48601309102" if near_miss else X_PHONE
        return body("Nowy Klient Telefon", "Wrocław", phone(value, "Pan Nowy"))
    if rule == EMAIL:
        value = "y-k01@farm.example.invalid" if near_miss else X_EMAIL
        return body("Nowy Klient Mail", "Wrocław", email(value, primary=True))
    town = "Krakóv" if near_miss else X_TOWN
    return body(X_NAME, town, phone("+48601309199"), postal_code="30-001")


RULES = (PHONE, EMAIL, NAME_AND_TOWN)
OPERATIONS = ("create", "edit")


def target(crm: Crm, operation: str, rep_a: Any) -> str | None:
    if operation == "create":
        return None
    return created(rep_a, body("Gospodarstwo Igrekowe", "Gdańsk", phone("+48601309111")))


def stored_as_sent(answer: dict[str, Any], sent: dict[str, Any]) -> None:
    for key in ("name", "town", "street", "postal_code"):
        assert answer.get(key) == sent.get(key), key
    assert [(c["kind"], c["value"], c["note"]) for c in answer["contacts"]] == [
        (c["kind"], c["value"], c["note"]) for c in sent["contacts"]
    ]


@pytest.mark.parametrize("operation", OPERATIONS)
@pytest.mark.parametrize("rule", RULES)
def test_k01_a_matched_save_is_stored_as_sent_and_carries_the_warning(
    crm: Crm, rule: str, operation: str
) -> None:
    rep_a = crm.login(REP_A, ["rep"])
    x = created(rep_a, x_body())
    y = target(crm, operation, rep_a)
    sent = matching(rule)
    counts = crm.counts()

    response = save(rep_a, operation, sent, y)

    assert response.status_code == SUCCESS[operation], response.text[:300]
    saved = response.json()["id"]
    if y is not None:
        assert saved == y
    assert list(response.json())[-1] == FIELD
    assert entries_by_id(response) == {x: [rule]}
    read = read_json(rep_a, saved)
    assert without_warning(response) == read
    stored_as_sent(read, sent)
    added = {"customer": 1, "customer_contact": 1} if operation == "create" else {}
    assert {t: crm.counts()[t] - counts[t] for t in counts} == {
        "customer": added.get("customer", 0),
        "customer_contact": added.get("customer_contact", 0),
    }


@pytest.mark.parametrize("operation", OPERATIONS)
@pytest.mark.parametrize("rule", RULES)
def test_k01_contrast_a_one_character_miss_is_saved_without_the_field(
    crm: Crm, rule: str, operation: str
) -> None:
    rep_a = crm.login(REP_A, ["rep"])
    created(rep_a, x_body())
    y = target(crm, operation, rep_a)
    sent = matching(rule, near_miss=True)

    response = save(rep_a, operation, sent, y)

    assert_unwarned(response, SUCCESS[operation])
    assert response.json() == read_json(rep_a, response.json()["id"])


def test_k01_edge_the_matched_value_is_the_second_of_three_contacts(crm: Crm) -> None:
    rep_a = crm.login(REP_A, ["rep"])
    x = created(rep_a, x_body())
    sent = body(
        "Klient Trzy Kontakty",
        None,
        phone("+48601309121"),
        email(X_EMAIL),
        phone("+48601309122"),
    )
    response = save(rep_a, "create", sent, None)
    assert response.status_code == 201, response.text[:300]
    assert entries_by_id(response) == {x: [EMAIL]}


def test_k01_edge_a_retried_create_is_stored_twice_and_the_second_is_warned(crm: Crm) -> None:
    rep_a = crm.login(REP_A, ["rep"])
    sent = body("Klient Ponowiony", "Opole", phone("+48601309131"))
    first = save(rep_a, "create", sent, None)
    assert_unwarned(first, 201)
    second = save(rep_a, "create", sent, None)
    assert second.status_code == 201, second.text[:300]
    assert entries_by_id(second) == {first.json()["id"]: ruled(PHONE, NAME_AND_TOWN)}
    rows = crm.pg.rows("SELECT count(*) FROM customer WHERE name = %s", ("Klient Ponowiony",))
    assert rows == [(2,)]


def test_k01_edge_fifty_contacts_each_matching_another_customer_warn_about_all(
    crm: Crm,
) -> None:
    rep_a = crm.login(REP_A, ["rep"])
    numbers = [f"+4860131{index:04d}" for index in range(50)]
    holders = {
        created(rep_a, body(f"Posiadacz {i}", None, phone(n))) for i, n in enumerate(numbers)
    }
    response = save(rep_a, "create", body("Klient Pięćdziesiąt", None, *map(phone, numbers)), None)
    assert response.status_code == 201, response.text[:300]
    found = entries_by_id(response)
    assert set(found) == holders
    assert all(rules == [PHONE] for rules in found.values())
    saved, contacts = stored_once(crm, "Klient Pięćdziesiąt")
    assert saved == response.json()["id"]
    assert [value for _, value, _ in contacts] == numbers


def test_k01_edge_a_seeded_customer_holding_the_value_counts(crm: Crm, seed: Seeder) -> None:
    rep_a = crm.login(REP_A, ["rep"])
    seeded = seeded_customer(crm, seed, REP_A, "eko309-k01-seeded", x_body())
    response = save(rep_a, "create", matching(PHONE), None)
    assert response.status_code == 201, response.text[:300]
    assert entries_by_id(response) == {seeded: [PHONE]}


def test_k01_edge_an_archived_holder_still_warns_g1_a(crm: Crm) -> None:
    rep_a = crm.login(REP_A, ["rep"])
    x = created(rep_a, x_body())
    assert archive(rep_a, x).status_code == 200
    response = save(rep_a, "create", matching(PHONE), None)
    assert response.status_code == 201, response.text[:300]
    assert entries_by_id(response) == {x: [PHONE]}


def test_k01_edge_contrast_a_value_held_by_no_customer_does_not_warn(crm: Crm) -> None:
    rep_a = crm.login(REP_A, ["rep"])
    x = created(rep_a, x_body())
    assert archive(rep_a, x).status_code == 200
    response = save(rep_a, "create", matching(PHONE, near_miss=True), None)
    assert_unwarned(response, 201)
