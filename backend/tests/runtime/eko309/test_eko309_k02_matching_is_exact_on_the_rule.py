"""EKO-3-09 K-02 (CUS-7, CUS-8; G-2 A, G-5 A, G-9 A, G-12 A; A-4 B): the match is exact on the
stated rule, nothing looser and nothing stricter, and a customer never matches itself.

A phone is compared on its stored E.164 form; an e-mail, a name and a town after folding both
sides with `casefold()` under `pg_unicode_fast` in the statement; the name rule needs both name
and town, and a customer with no town never matches by name. On an edit, a value the customer
already held before the edit, folded by the same rule, does not warn again.

Each test pairs a near-hit with a near-miss differing in one element. Requests go to the API
directly: normalisation in the form proves nothing here.
"""

import unicodedata
from typing import Any

import httpx
import pytest

from tests.runtime.eko201.conftest import Browser
from tests.runtime.eko301.conftest import REP_A, Crm
from tests.runtime.eko305.conftest import edit
from tests.runtime.eko309.conftest import (
    EMAIL,
    NAME_AND_TOWN,
    PHONE,
    assert_unwarned,
    body,
    create,
    created,
    email,
    empty_customers,
    entries_by_id,
    phone,
    ruled,
)

pytestmark = pytest.mark.runtime


@pytest.fixture
def rep_a(crm: Crm) -> Browser:
    return crm.login(REP_A, ["rep"])


def warned_by(response: httpx.Response, holder: str, *rules: str) -> None:
    assert response.status_code in (200, 201), response.text[:300]
    assert entries_by_id(response) == {holder: ruled(*rules)}


def test_k02_a_national_phone_matches_its_stored_international_form(rep_a: Browser) -> None:
    x = created(rep_a, body("Posiadacz Telefonu", None, phone("+48600100200")))
    warned_by(create(rep_a, body("Nowy A", None, phone("(600) 100 200"))), x, PHONE)
    assert_unwarned(create(rep_a, body("Nowy B", None, phone("(600) 100 201"))), 201)


def test_k02_an_email_matches_ignoring_case_and_a_one_letter_change_does_not(
    rep_a: Browser,
) -> None:
    x = created(rep_a, body("Posiadacz Maila", None, email("jan@example.invalid")))
    warned_by(create(rep_a, body("Nowy A", None, email("Jan@Example.INVALID"))), x, EMAIL)
    assert_unwarned(create(rep_a, body("Nowy B", None, email("Jam@Example.INVALID"))), 201)


def test_k02_an_email_is_folded_not_lowered(rep_a: Browser) -> None:
    """`lower()` keeps `ß`; `casefold()` makes it `ss` (G-9 A)."""
    x = created(rep_a, body("Posiadacz Straße", None, email("strasse@example.invalid")))
    warned_by(create(rep_a, body("Nowy A", None, email("STRAßE@example.invalid"))), x, EMAIL)


def test_k02_name_and_town_match_ignoring_case_and_edge_spaces(rep_a: Browser) -> None:
    x = created(rep_a, body("Jan Kowalski", "Kraków"))
    warned_by(create(rep_a, body(" jan kowalski ", " KRAKÓW ")), x, NAME_AND_TOWN)


@pytest.mark.parametrize(
    ("name", "town"),
    [
        ("Jan Kowalski", "Tarnów"),
        ("Jan Nowak", "Kraków"),
        ("Jan Kowalski", "Krakow"),
        ("Jan  Kowalski", "Kraków"),
    ],
    ids=["other-town", "other-name", "no-diacritic", "double-inner-space"],
)
def test_k02_contrast_name_and_town_differing_in_one_element_do_not_match(
    rep_a: Browser, name: str, town: str
) -> None:
    created(rep_a, body("Jan Kowalski", "Kraków"))
    assert_unwarned(create(rep_a, body(name, town)), 201)


def test_k02_name_and_town_are_folded_not_lowered(rep_a: Browser) -> None:
    x = created(rep_a, body("STRASSE", "STRASSE"))
    warned_by(create(rep_a, body("straße", "Straße")), x, NAME_AND_TOWN)


def test_k02_a_name_sent_decomposed_matches_its_composed_twin(rep_a: Browser) -> None:
    x = created(rep_a, body("Łukasz Żółć", "Łódź"))
    decomposed = unicodedata.normalize("NFD", "łukasz żółć")
    assert decomposed != unicodedata.normalize("NFC", decomposed)
    warned_by(create(rep_a, body(decomposed, "ŁÓDŹ")), x, NAME_AND_TOWN)
    assert_unwarned(create(rep_a, body("Lukasz Zolc", "Lodz")), 201)


def test_k02_two_customers_without_a_town_never_match_by_name(rep_a: Browser) -> None:
    created(rep_a, body("Bez Miejscowości", None))
    assert_unwarned(create(rep_a, body("Bez Miejscowości", None)), 201)
    assert_unwarned(create(rep_a, body("Bez Miejscowości", "   ")), 201)
    assert_unwarned(create(rep_a, body("Bez Miejscowości", "Tczew")), 201)


def test_k02_contrast_the_same_two_customers_given_one_town_match(rep_a: Browser) -> None:
    x = created(rep_a, body("Z Miejscowością", "Tczew"))
    warned_by(create(rep_a, body("Z Miejscowością", "Tczew")), x, NAME_AND_TOWN)


def test_k02_a_holder_without_a_town_does_not_match_one_with_a_town(rep_a: Browser) -> None:
    created(rep_a, body("Pół Adresu", "Tczew"))
    assert_unwarned(create(rep_a, body("Pół Adresu", None)), 201)


def test_k02_a_customer_with_no_contacts_never_matches_by_contact(rep_a: Browser) -> None:
    created(rep_a, body("Bez Kontaktów", None))
    assert_unwarned(create(rep_a, body("Inny Bez Kontaktów", None)), 201)


def test_k02_contacts_in_another_order_give_the_same_warning(crm: Crm, rep_a: Browser) -> None:
    contacts = [phone("+48601309201"), email("w-k02@farm.example.invalid")]
    found = []
    for ordered in (contacts, contacts[::-1]):
        empty_customers(crm.pg)
        x = created(rep_a, body("Kolejność X", None, phone("+48601309201")))
        w = created(rep_a, body("Kolejność W", None, email("w-k02@farm.example.invalid")))
        response = create(rep_a, body("Nowy Kolejność", None, *ordered))
        found.append({{x: "X", w: "W"}[k]: v for k, v in entries_by_id(response).items()})
    assert found[0] == found[1] == {"X": [PHONE], "W": [EMAIL]}


def test_k02_a_value_repeated_in_the_saved_customers_own_contacts_is_no_match(
    rep_a: Browser,
) -> None:
    twice = [
        phone("+48601309211"),
        phone("+48601309211"),
        email("a@b.example.invalid"),
        email("A@B.example.invalid"),
    ]
    assert_unwarned(create(rep_a, body("Sam Ze Sobą", "Puck", *twice)), 201)


def full(name: str, town: str | None, *contacts: dict[str, Any]) -> dict[str, Any]:
    return body(name, town, *contacts, street="ul. Własna 2")


def test_k02_an_edit_resending_its_own_values_is_never_warned_about_itself(
    rep_a: Browser,
) -> None:
    own = full("Klient Własny", "Kalisz", phone("+48601309221"), email("own@farm.example.invalid"))
    x = created(rep_a, own)
    response = edit(rep_a, x, own)
    assert_unwarned(response, 200)


def test_k02_contrast_the_same_values_sent_to_another_customer_warn(rep_a: Browser) -> None:
    own = full("Klient Własny", "Kalisz", phone("+48601309221"), email("own@farm.example.invalid"))
    x = created(rep_a, own)
    y = created(rep_a, full("Klient Drugi", "Konin", phone("+48601309222")))
    warned_by(edit(rep_a, y, own), x, PHONE, EMAIL, NAME_AND_TOWN)


def held_scene(rep_a: Browser) -> tuple[str, str]:
    """X holds P; Y already holds P too (stored before this rule existed, or saved unwarned)."""
    x = created(rep_a, full("Posiadacz P", "Gniezno", phone("+48601309231")))
    y = created(rep_a, full("Igrek", "Słupsk", phone("+48601309231", "stara notatka")))
    return x, y


def test_k02_an_edit_changing_an_unrelated_field_does_not_warn_for_a_value_held_g5_a(
    rep_a: Browser,
) -> None:
    _, y = held_scene(rep_a)
    changed = full("Igrek", "Słupsk", phone("+48601309231", "nowa notatka"))
    changed["postal_code"] = "76-200"
    assert_unwarned(edit(rep_a, y, changed), 200)


def test_k02_contrast_an_edit_adding_the_value_for_the_first_time_warns(
    rep_a: Browser,
) -> None:
    x = created(rep_a, full("Posiadacz P", "Gniezno", phone("+48601309231")))
    y = created(rep_a, full("Igrek", "Słupsk", phone("+48601309239")))
    sent = full("Igrek", "Słupsk", phone("+48601309239"), phone("+48601309231"))
    warned_by(edit(rep_a, y, sent), x, PHONE)


def test_k02_an_email_already_held_in_another_case_does_not_warn_again(rep_a: Browser) -> None:
    created(rep_a, full("Posiadacz E", None, email("held@farm.example.invalid")))
    y = created(rep_a, full("Igrek E", None, email("held@farm.example.invalid")))
    sent = full("Igrek E", None, email("HELD@farm.example.invalid"))
    assert_unwarned(edit(rep_a, y, sent), 200)


def test_k02_a_name_or_town_edit_changing_only_case_or_edge_spaces_is_held_g12_a(
    rep_a: Browser,
) -> None:
    created(rep_a, full("Bliźniak", "Sopot"))
    y = created(rep_a, full("Bliźniak", "Sopot"))
    assert_unwarned(edit(rep_a, y, full("  BLIŹNIAK ", "sopot ")), 200)


def test_k02_contrast_an_edit_moving_a_held_name_to_the_twins_town_warns(rep_a: Browser) -> None:
    x = created(rep_a, full("Bliźniak", "Sopot"))
    y = created(rep_a, full("Bliźniak", "Gdynia"))
    warned_by(edit(rep_a, y, full("Bliźniak", "Sopot")), x, NAME_AND_TOWN)


def test_k02_an_edit_giving_a_town_to_a_customer_that_had_none_is_not_held(
    rep_a: Browser,
) -> None:
    x = created(rep_a, full("Bezdomny", "Sopot"))
    y = created(rep_a, full("Bezdomny", None))
    warned_by(edit(rep_a, y, full("Bezdomny", "Sopot")), x, NAME_AND_TOWN)
