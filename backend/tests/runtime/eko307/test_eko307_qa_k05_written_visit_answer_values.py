"""EKO-3-07 K-05, QA contrast (G-6 A; developer assumption A-05: the answer to a successful visit
write carries the customer values exactly as a read by the same caller does): a caller holding
`rep` and `manager` changes and cancels its own visit on another rep's customer, and each answer
carries the customer's name and address, equal to its own read of the visit.

The K-06 test of this caller checks only the status, so a write answer that withheld the customer
values its caller may read passed it. The contrast is the same visit read by the same caller; the
only difference is the operation. Runtime, on real PostgreSQL and the OIDC stub; every value is
synthetic.
"""

from datetime import timedelta

import pytest

from tests.runtime.eko201.conftest import FakeClock
from tests.runtime.eko301.conftest import REP_AND_MANAGER, REP_B, Crm
from tests.runtime.eko307.conftest import NOW, plant_customer, plant_visit
from tests.runtime.eko401.conftest import read_visit
from tests.runtime.eko402.conftest import cancel, change_body, edit

pytestmark = pytest.mark.runtime

NAME = "Gospodarstwo QA K05 Obce"
STREET = "ul. Lipowa 3"
# Warsaw date of the visit: the day after the instant.
DAY = "2026-11-13"


def test_k05_qa_a_write_answer_carries_the_customer_values_its_caller_reads(
    crm: Crm, clock: FakeClock
) -> None:
    assert clock.at == NOW
    both = crm.login(REP_AND_MANAGER, ["rep", "manager"])
    crm.login(REP_B, ["rep"])
    elsewhere = plant_customer(crm.pg, REP_B, NAME, street=STREET)
    starts = NOW + timedelta(days=1)
    planted = plant_visit(crm.pg, REP_AND_MANAGER, elsewhere, starts, starts + timedelta(hours=1))
    read = read_visit(both, planted)
    assert read.status_code == 200, read.text[:300]
    assert (read.json()["customer"]["name"], read.json()["customer"]["street"]) == (NAME, STREET)
    changed = edit(both, planted, change_body((DAY, "10:00"), (DAY, "11:00")))
    assert changed.status_code == 200, changed.text[:300]
    assert changed.json()["customer"] == read.json()["customer"]
    cancelled = cancel(both, planted)
    assert cancelled.status_code == 200, cancelled.text[:300]
    assert cancelled.json()["customer"] == read.json()["customer"]
