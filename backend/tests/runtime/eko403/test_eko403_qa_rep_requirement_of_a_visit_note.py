"""EKO-4-03 QA, K-01 (ADR-0003-C45, gate 1 G-1 A): a note on a visit needs `rep`, judged on the
caller's own visit.

The K-01 contrast "MANAGER naming REP_A's visit gets 403" passes through a second mechanism, the
not-permitted lookup of an all-records caller (ADR-0003-C44 pattern), which answers 403 for a visit
the caller can read but does not own. With the `rep` requirement removed that lookup still answers
403, so that contrast cannot tell whether the requirement exists (QA mutation EKO-4-03/M-04). The
only scenario that reaches the requirement alone is a caller without `rep` naming a visit it owns:
the owner of a visit whose token no longer holds `rep`. Runtime, on real PostgreSQL and the OIDC
stub; every value is synthetic.
"""

from datetime import UTC, datetime

import pytest

from tests.runtime.eko201.conftest import FakeClock
from tests.runtime.eko301.conftest import REP_AND_MANAGER, Crm
from tests.runtime.eko401.conftest import (
    NOT_PERMITTED,
    customer,
    planned_id,
    status_and_json,
    visit_body,
)
from tests.runtime.eko403.conftest import add_to_customer, add_to_visit, added, note_rows

pytestmark = pytest.mark.runtime

START = datetime(2026, 11, 20, 8, 0, tzinfo=UTC)
DAY = "2026-12-04"


def test_k01_qa_an_owner_without_rep_adds_no_note_to_its_own_visit(crm: Crm) -> None:
    crm.app.state.clock = FakeClock(START)
    owner = crm.login(REP_AND_MANAGER, ["rep", "manager"])
    own_customer = customer(owner, "Gospodarstwo QA K01 bez roli")
    own_visit = planned_id(owner, visit_body(own_customer, (DAY, "10:00"), (DAY, "11:00")))
    before = note_rows(crm.pg)

    # The same subject, the same own visit; only `rep` is gone from the verified token.
    without_rep = crm.login(REP_AND_MANAGER, ["manager"])
    refused = add_to_visit(without_rep, own_visit, {"text": "Bez roli przedstawiciela"})
    assert status_and_json(refused) == NOT_PERMITTED
    assert note_rows(crm.pg) == before

    # Contrast: with `rep` back, the same add on the same own visit is stored.
    with_rep = crm.login(REP_AND_MANAGER, ["rep", "manager"])
    shown = added(add_to_visit(with_rep, own_visit, {"text": "Z rolą przedstawiciela"}))
    assert (shown["visit_id"], shown["customer_id"]) == (own_visit, own_customer)
    assert len(note_rows(crm.pg)) == len(before) + 1


def test_k01_qa_an_owner_without_rep_still_adds_a_customer_level_note(crm: Crm) -> None:
    """The `rep` requirement is the visit note's only: a customer-level note is written under the
    visibility scope, which `manager` alone holds (NOT-2), so the refusal above is not a general
    refusal of the manager-only token."""
    crm.app.state.clock = FakeClock(START)
    owner = crm.login(REP_AND_MANAGER, ["rep", "manager"])
    own_customer = customer(owner, "Gospodarstwo QA K01 klient")
    without_rep = crm.login(REP_AND_MANAGER, ["manager"])
    shown = added(add_to_customer(without_rep, own_customer, {"text": "Uwaga kierownika"}))
    assert (shown["visit_id"], shown["by_manager"]) == (None, True)
