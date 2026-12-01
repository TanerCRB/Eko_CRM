"""EKO-4-03 QA, K-06 (ACC-8, PRH-5): the first note of a visit and of a customer changes no other
record.

The K-06 scenario snapshots the rows after its scene has already written notes on the same visit
and customer, so a write effect that happens only once, on the first note (a "has notes" flag, a
backfilled empty value), is already in the "before" snapshot and compares equal (QA mutations
EKO-4-03/M-38 and M-39 survived it). Here the snapshot is taken before any note exists on that
visit or customer. Runtime, on real PostgreSQL and the OIDC stub; every value is synthetic.
"""

from datetime import UTC, datetime

import pytest

from tests.runtime.eko201.conftest import FakeClock
from tests.runtime.eko301.conftest import MANAGER, REP_A, Crm
from tests.runtime.eko305.conftest import snapshot
from tests.runtime.eko401.conftest import customer, planned_id, visit_body, visit_rows
from tests.runtime.eko403.conftest import add_to_customer, add_to_visit, added, note_count
from tests.runtime.eko403.test_eko403_k06_writes_only_the_note_no_call_no_text_in_logs import (
    every_row_but_notes_and_visits,
)

pytestmark = pytest.mark.runtime

DAY = "2026-12-03"


def test_k06_qa_the_first_notes_of_a_visit_and_a_customer_change_no_other_record(
    crm: Crm,
) -> None:
    crm.app.state.clock = FakeClock(datetime(2026, 11, 20, 8, 0, tzinfo=UTC))
    rep_a = crm.login(REP_A, ["rep"])
    manager = crm.login(MANAGER, ["manager"])
    customer_a = customer(rep_a, "Gospodarstwo QA K06 pierwsza")
    visit_a = planned_id(rep_a, visit_body(customer_a, (DAY, "10:00"), (DAY, "11:00")))
    assert note_count(crm.pg) == 0, "a note exists already: the first write would not be measured"
    customers_before = snapshot(crm)
    visits_before = visit_rows(crm.pg)
    tables_before = every_row_but_notes_and_visits(crm.pg)

    on_visit = added(add_to_visit(rep_a, visit_a, {"text": "Pierwsza notatka wizyty"}))
    on_customer = added(add_to_customer(rep_a, customer_a, {"text": "Pierwsza notatka klienta"}))
    by_manager = added(add_to_customer(manager, customer_a, {"text": "Pierwsza kierownika"}))

    assert snapshot(crm) == customers_before
    assert visit_rows(crm.pg) == visits_before
    assert every_row_but_notes_and_visits(crm.pg) == tables_before
    # Contrast: the three notes were written, on that visit and that customer.
    assert note_count(crm.pg) == 3
    assert (on_visit["visit_id"], on_customer["customer_id"], by_manager["customer_id"]) == (
        visit_a,
        customer_a,
        customer_a,
    )
