"""EKO-3-09 K-05 (G-4 A / A-3 A; ADR-0003-C38, C40, C41; draft C43): the order is access, body,
scope, state, NIP constraint, commit, warning. A refused save carries no warning, its answer is
byte-equal to the same refusal without the match, and the lookup is never run for it. The lookup
runs after the commit in a transaction of its own, so a failure of it alone answers the success
without the field and never loses or doubles the save.

The database's refusal of the lookup's own statement is made real: once the save committed, a
second session holds an exclusive lock on `customer` and the lookup's transaction is given a
short `lock_timeout`, so PostgreSQL cancels exactly that statement. The in-process fault is a
driver error raised as the lookup's statement is sent.
"""

from collections.abc import Callable
from typing import Any

import httpx
import pytest

from tests.runtime.eko201.conftest import Browser
from tests.runtime.eko301.conftest import MANAGER, REP_A, REP_AND_MANAGER, REP_B, Crm
from tests.runtime.eko303.conftest import same_answer
from tests.runtime.eko305.conftest import archive, edit, read_json
from tests.runtime.eko309.conftest import (
    PHONE,
    LookupFault,
    Statements,
    assert_unwarned,
    body,
    create,
    created,
    empty_customers,
    entries_by_id,
    is_lookup,
    masked,
    phone,
    stored_once,
)
from tests.support import eko302_nip as nips

pytestmark = pytest.mark.runtime

P, P_PRIME = "+48601309501", "+48601309502"
Send = Callable[[str], httpx.Response]
N = nips.valid_nip(309501)
FREE = nips.valid_nip(309511)


def refused(crm: Crm, statements: Statements, send: Send, value: str) -> httpx.Response:
    """A refusal: nothing stored, nothing changed, and no lookup statement sent."""
    counts = crm.counts()
    before = len(statements.seen)
    response = send(value)
    assert crm.counts() == counts
    assert [s for s in statements.seen[before:] if is_lookup(s)] == []
    return response


@pytest.fixture
def scene(crm: Crm) -> dict[str, Any]:
    rep_a = crm.login(REP_A, ["rep"])
    return {
        "rep_a": rep_a,
        "rep_b": crm.login(REP_B, ["rep"]),
        "manager": crm.login(REP_AND_MANAGER, ["rep", "manager"]),
        "x": created(rep_a, body("Gospodarstwo X", "Bytom", phone(P), tax_id=N)),
        "y": created(rep_a, body("Gospodarstwo Y", "Zabrze", phone("+48601309509"))),
    }


def with_phone(value: str, **fields: Any) -> dict[str, Any]:
    return body("Zapis K05", "Gliwice", phone(value), **fields)


def test_k05_a_a_taken_nip_answers_the_unchanged_409_with_or_without_a_match(
    crm: Crm, scene: dict[str, Any], statements: Statements
) -> None:
    rep_a, manager, y = scene["rep_a"], scene["manager"], scene["y"]
    sends: list[Send] = [
        lambda value: create(rep_a, with_phone(value, tax_id=N)),
        lambda value: edit(rep_a, y, with_phone(value, tax_id=N)),
        lambda value: create(manager, with_phone(value, tax_id=N)),
        lambda value: edit(manager, y, with_phone(value, tax_id=N)),
    ]
    for send in sends:
        matched = refused(crm, statements, send, P)
        unmatched = refused(crm, statements, send, P_PRIME)
        assert matched.status_code == 409, matched.text[:300]
        assert same_answer(matched, unmatched)
    manager_answer = create(manager, with_phone(P, tax_id=N)).json()
    assert set(manager_answer) == {"detail", "existing_customer_id"}


def test_k05_a_contrast_the_same_body_with_a_free_nip_is_stored_and_warned(
    crm: Crm, scene: dict[str, Any]
) -> None:
    response = create(scene["rep_a"], with_phone(P, tax_id=FREE))
    assert response.status_code == 201, response.text[:300]
    assert entries_by_id(response) == {scene["x"]: [PHONE]}


def test_k05_b_an_invalid_body_answers_the_unchanged_422_and_probes_nothing(
    crm: Crm, scene: dict[str, Any], statements: Statements
) -> None:
    rep_a, y = scene["rep_a"], scene["y"]
    sends: list[Send] = [
        lambda value: create(rep_a, with_phone(value, postal_code="00000")),
        lambda value: edit(rep_a, y, with_phone(value, postal_code="00000")),
    ]
    for send in sends:
        matched = refused(crm, statements, send, P)
        unmatched = refused(crm, statements, send, P_PRIME)
        assert matched.status_code == 422, matched.text[:300]
        assert same_answer(matched, unmatched)


def test_k05_b_contrast_the_corrected_body_is_stored_and_warned(
    crm: Crm, scene: dict[str, Any]
) -> None:
    response = create(scene["rep_a"], with_phone(P, postal_code="00-000"))
    assert response.status_code == 201, response.text[:300]
    assert entries_by_id(response) == {scene["x"]: [PHONE]}


def test_k05_c_other_refusals_are_unchanged_and_probe_nothing(
    crm: Crm, scene: dict[str, Any], statements: Statements
) -> None:
    rep_a, rep_b, y = scene["rep_a"], scene["rep_b"], scene["y"]
    manager_only = crm.login(MANAGER, ["manager"])
    expected_bodies: list[tuple[Send, bytes]] = [
        (lambda value: edit(rep_b, y, with_phone(value)), b'{"detail":"not found"}'),
        (lambda value: create(manager_only, with_phone(value)), b'{"detail":"not permitted"}'),
    ]
    for send, expected in expected_bodies:
        matched = refused(crm, statements, send, P)
        unmatched = refused(crm, statements, send, P_PRIME)
        assert matched.content == expected, matched.text[:300]
        assert same_answer(matched, unmatched)
    assert archive(rep_a, y).status_code == 200

    def archived_edit(value: str) -> httpx.Response:
        return edit(rep_a, y, with_phone(value))

    matched = refused(crm, statements, archived_edit, P)
    unmatched = refused(crm, statements, archived_edit, P_PRIME)
    assert matched.content == b'{"detail":"restore it first"}', matched.text[:300]
    assert same_answer(matched, unmatched)


def faulted_world(
    crm: Crm, rep_a: Browser, fault: LookupFault, x_value: str, mode: str | None, name: str
) -> httpx.Response:
    empty_customers(crm.pg)
    created(rep_a, body("Gospodarstwo X", "Bytom", phone(x_value)))
    fault.mode = mode
    response = create(rep_a, body(name, "Gliwice", phone(P, "Pan K05")))
    fault.release()
    assert response.status_code == 201, response.text[:300]
    return response


@pytest.mark.parametrize("mode", ["database", "process"])
def test_k05_d_a_failed_lookup_answers_the_success_unwarned_and_stores_the_save_once(
    crm: Crm, fault: LookupFault, mode: str
) -> None:
    rep_a = crm.login(REP_A, ["rep"])
    failed = faulted_world(crm, rep_a, fault, P, mode, "Zapis Awaria")
    failed_masked = masked(failed, {failed.json()["id"]: "SAVED"})
    assert fault.fired == 1
    assert_unwarned(failed, 201)
    saved, contacts = stored_once(crm, "Zapis Awaria")
    assert saved == failed.json()["id"]
    assert contacts == [("phone", P, "Pan K05")]
    assert read_json(rep_a, saved) == failed.json()
    unmatched = faulted_world(crm, rep_a, fault, P_PRIME, None, "Zapis Awaria")
    unmatched_masked = masked(unmatched, {unmatched.json()["id"]: "SAVED"})
    assert failed_masked == unmatched_masked


@pytest.mark.parametrize("mode", ["database", "process"])
def test_k05_d_a_failed_lookup_on_edit_keeps_the_edit_and_answers_it_unwarned(
    crm: Crm, fault: LookupFault, mode: str
) -> None:
    rep_a = crm.login(REP_A, ["rep"])
    created(rep_a, body("Gospodarstwo X", "Bytom", phone(P)))
    y = created(rep_a, body("Gospodarstwo Y", "Zabrze", phone("+48601309509")))
    fault.mode = mode
    response = edit(rep_a, y, body("Gospodarstwo Y", "Zabrze", phone(P, "Pan K05")))
    fault.release()
    assert fault.fired == 1
    assert_unwarned(response, 200)
    assert read_json(rep_a, y) == response.json()
    assert stored_once(crm, "Gospodarstwo Y")[1] == [("phone", P, "Pan K05")]


def test_k05_d_contrast_without_the_fault_the_same_save_is_warned(
    crm: Crm, fault: LookupFault
) -> None:
    rep_a = crm.login(REP_A, ["rep"])
    response = faulted_world(crm, rep_a, fault, P, None, "Zapis Awaria")
    x, _ = stored_once(crm, "Gospodarstwo X")
    assert entries_by_id(response) == {x: [PHONE]}
