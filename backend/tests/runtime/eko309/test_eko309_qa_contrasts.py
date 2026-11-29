"""EKO-3-09, QA contrasts for K-02 and K-06: the cases the developer's suite left a mutation
alive through, each paired with its one-element contrast.

- K-02, folding direction: the developer's `ß` tests put `ß` on the sent side only. Folding the
  sent value in Python and lowering the stored one (`lower(column) = casefold(sent)`) then still
  matches, so "folding moved out of the statement" survived. Here `ß` is the stored value.
- K-02, self on edit: the developer's self test resends values the customer already held, so the
  G-5 "already held" rule alone keeps it unwarned and self-exclusion is not what it observes.
  Here the edit gives the customer a value nobody else holds.
- K-06, isolation of the matched row: the developer's matched customer is active and has no
  dataset key, so a lookup clearing `archived_at` or `dataset_key` on it changes nothing a
  byte comparison can see. Here the matched customer is seeded and archived.

Every value is synthetic (ADR-0005).
"""

from typing import Any

import pytest

from tests.runtime.eko201.conftest import Browser
from tests.runtime.eko301.conftest import MANAGER, REP_A, REP_B, Crm
from tests.runtime.eko305.conftest import archive, edit, others, seeded_customer, snapshot
from tests.runtime.eko306.conftest import Seeder
from tests.runtime.eko309.conftest import (
    EMAIL,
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


@pytest.fixture
def rep_a(crm: Crm) -> Browser:
    return crm.login(REP_A, ["rep"])


# K-02: `ß` stored, `SS` sent. casefold() on both sides in the statement makes both `ss`;
# lower() of the stored side keeps `ß`, so any rule that does not fold the stored side misses.
def test_eko309_qa_k02_a_stored_sharp_s_email_matches_a_sent_double_s(rep_a: Browser) -> None:
    x = created(rep_a, body("Posiadacz Ulicy", None, email("straße-qa@example.invalid")))
    response = create(rep_a, body("Nowy Ulica", None, email("STRASSE-QA@example.invalid")))
    assert response.status_code == 201, response.text[:300]
    assert entries_by_id(response) == {x: [EMAIL]}


def test_eko309_qa_k02_contrast_a_sent_single_s_does_not_match_the_stored_sharp_s(
    rep_a: Browser,
) -> None:
    created(rep_a, body("Posiadacz Ulicy", None, email("straße-qa@example.invalid")))
    assert_unwarned(
        create(rep_a, body("Nowy Ulica", None, email("STRASE-QA@example.invalid"))), 201
    )


def test_eko309_qa_k02_a_stored_sharp_s_name_and_town_match_a_sent_double_s(
    rep_a: Browser,
) -> None:
    x = created(rep_a, body("Gospodarstwo Großmann", "Großdorf"))
    response = create(rep_a, body("GOSPODARSTWO GROSSMANN", "GROSSDORF"))
    assert response.status_code == 201, response.text[:300]
    assert entries_by_id(response) == {x: [NAME_AND_TOWN]}


def test_eko309_qa_k02_contrast_a_sent_single_s_town_does_not_match_the_stored_sharp_s(
    rep_a: Browser,
) -> None:
    created(rep_a, body("Gospodarstwo Großmann", "Großdorf"))
    assert_unwarned(create(rep_a, body("GOSPODARSTWO GROSSMANN", "GROSDORF")), 201)


# K-02, self on edit: after the edit's commit the customer holds the new value itself, so only
# self-exclusion keeps it out of its own warning; the value is new, so "already held" is no help.
def test_eko309_qa_k02_an_edit_giving_a_new_value_nobody_else_holds_is_not_warned_about_itself(
    rep_a: Browser,
) -> None:
    y = created(rep_a, body("Klient Sam", "Kutno", phone("+48601309701")))
    sent = body("Klient Sam", "Kutno", phone("+48601309701"), email("nowy-qa@farm.example.invalid"))
    assert_unwarned(edit(rep_a, y, sent), 200)


def test_eko309_qa_k02_contrast_the_same_new_value_held_by_another_customer_warns(
    rep_a: Browser,
) -> None:
    x = created(rep_a, body("Klient Inny", "Łęczyca", email("nowy-qa@farm.example.invalid")))
    y = created(rep_a, body("Klient Sam", "Kutno", phone("+48601309701")))
    sent = body("Klient Sam", "Kutno", phone("+48601309701"), email("nowy-qa@farm.example.invalid"))
    response = edit(rep_a, y, sent)
    assert response.status_code == 200, response.text[:300]
    assert entries_by_id(response) == {x: [EMAIL]}


# K-06: the matched customer carries a dataset key and an archive time, so a lookup that writes
# either one is a byte difference in its row.
P, E = "+48601309711", "zarchiwizowany-qa@farm.example.invalid"
X_KEY = "eko309-qa-k06-archived-seeded"


def matching() -> dict[str, Any]:
    return body("Zapis Pasujący", "Kępno", phone(P), email(E.upper()))


@pytest.mark.parametrize("caller", ["rep-create", "manager-edit"])
def test_eko309_qa_k06_a_warned_save_leaves_an_archived_seeded_match_byte_identical(
    crm: Crm, rep_a: Browser, seed: Seeder, caller: str
) -> None:
    x_body = body("Gospodarstwo Zarchiwizowane", "Ostrzeszów", phone(P, "Notatka"), email(E))
    x = seeded_customer(crm, seed, REP_A, X_KEY, x_body)
    assert archive(rep_a, x).status_code == 200
    if caller == "rep-create":
        saver, target = rep_a, None
    else:
        z = created(
            crm.login(REP_B, ["rep"]), body("Gospodarstwo Zet", "Syców", phone("+48601309712"))
        )
        saver, target = crm.login(MANAGER, ["manager"]), z
    before = snapshot(crm)
    stored_x = before[0][x]
    # The columns the mutation would write hold values a write can change.
    assert stored_x[11] == X_KEY and stored_x[12] is not None, stored_x

    response = create(saver, matching()) if target is None else edit(saver, target, matching())

    assert response.status_code == (201 if target is None else 200), response.text[:300]
    assert entries_by_id(response) == {x: ruled(PHONE, EMAIL)}
    saved = response.json()["id"]
    after = snapshot(crm)
    assert others(after, saved) == others(before, saved)
    # Contrast inside the same run: the saved customer's own row did appear or change.
    assert after[0][saved] != before[0].get(saved)
