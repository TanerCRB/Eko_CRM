"""EKO-5-04 K-05, QA contrast (VIS-11; ADR-0003-C44, the EKO-5-04 addendum's ADR-0003-C57): the
narrow boundary "the caller reads the visit but does not own it" for a caller holding `rep` only.

Rep A's visit V is Awaiting decision; its customer is reassigned to rep B after V ended, so V stays
with A (G-10 A). B now owns V's customer and reads V through it (the visit scope of a rep is "owns
the visit or its customer"), and B's write condition on the customer holds. Only the owner
condition keeps V out of B's prompt and keeps B from deciding it. The prompt read's statement
also runs under the visit-read scope, which lets B through here; this scenario is the one that
the read scope does not guard. Contrast, one element changed (the owner): B's own Awaiting-decision
visit of the same customer is prompted to B and B decides it.

Runtime, on real PostgreSQL 18, the OIDC stub and the Google test double; every value is synthetic.
"""

import pytest

from tests.runtime.eko301.conftest import MANAGER, REP_A, REP_B
from tests.runtime.eko502.conftest import Mirror, make_customer, read
from tests.runtime.eko504.conftest import (
    NOT_PERMITTED,
    after_the_end,
    answer,
    decide_cancel,
    decide_reschedule,
    deleted_in_google,
    drain,
    linked,
    prompted_ids,
    stored,
)

pytestmark = pytest.mark.runtime

GRANT_A = "rt-qa-k05-504-a"
GRANT_B = "rt-qa-k05-504-b"


def test_eko504_qa_k05_the_customers_new_owner_reads_the_visit_but_is_not_prompted_nor_decides(
    mirror: Mirror,
) -> None:
    rep_a = linked(mirror, REP_A, ["rep"], GRANT_A)
    linked(mirror, REP_B, ["rep"], GRANT_B)
    customer_id = make_customer(rep_a)
    v, _ = deleted_in_google(mirror, rep_a, GRANT_A, customer_id)
    # After V's end, so the reassignment leaves V with A (G-10 A).
    after_the_end(mirror, REP_A, ["rep"])
    manager = mirror.login(MANAGER, ["manager"])
    moved = manager.send(
        "POST", "/api/customers/reassign", json={"customer_ids": [customer_id], "target": REP_B}
    )
    assert moved.status_code == 204, moved.text[:300]
    rep_b = mirror.login(REP_B, ["rep"])
    # B reads V (through its customer): the visibility boundary is passed.
    assert read(rep_b, v)["state"] == "awaiting_decision"
    mirror.calendar.forget()
    before = stored(mirror.pg, v)

    assert prompted_ids(rep_b) == []
    assert answer(decide_reschedule(rep_b, v)) == NOT_PERMITTED
    assert answer(decide_cancel(rep_b, v)) == NOT_PERMITTED
    drain(mirror)

    assert stored(mirror.pg, v) == before
    assert mirror.calendar.writes() == []


def test_eko504_qa_k05_contrast_the_customers_new_owner_is_prompted_for_and_decides_its_own(
    mirror: Mirror,
) -> None:
    rep_a = linked(mirror, REP_A, ["rep"], GRANT_A)
    linked(mirror, REP_B, ["rep"], GRANT_B)
    customer_id = make_customer(rep_a)
    deleted_in_google(mirror, rep_a, GRANT_A, customer_id)
    after_the_end(mirror, REP_A, ["rep"])
    manager = mirror.login(MANAGER, ["manager"])
    moved = manager.send(
        "POST", "/api/customers/reassign", json={"customer_ids": [customer_id], "target": REP_B}
    )
    assert moved.status_code == 204, moved.text[:300]
    rep_b = mirror.login(REP_B, ["rep"])
    # B's own visit of the same customer, later than the clock, made Awaiting decision.
    w, _ = deleted_in_google(
        mirror,
        rep_b,
        GRANT_B,
        customer_id,
        start=("2026-12-03", "10:00"),
        end=("2026-12-03", "11:00"),
    )

    assert prompted_ids(rep_b) == [w]
    decided = decide_cancel(rep_b, w)
    assert decided.status_code == 200, decided.text[:300]
    assert decided.json()["state"] == "cancelled"
    assert prompted_ids(rep_b) == []
