"""EKO-5-04 assumption A-01 (for gate 2): an own visit that is both not Awaiting decision and of an
archived customer is answered by its state, 409 `not awaiting decision`, before the reschedule's
409 `restore it first`, as the VIS-10 changes judge the visit's state before its customer's.
Contrast: the same archived customer's visit Awaiting decision is answered `restore it first`
(K-02).

Runtime, on real PostgreSQL 18, the OIDC stub and the Google test double; every value is synthetic.
"""

import pytest

from tests.runtime.eko301.conftest import REP_A
from tests.runtime.eko502.conftest import Mirror, archive, make_customer, plan, read
from tests.runtime.eko504.conftest import (
    NOT_AWAITING,
    after_the_end,
    answer,
    decide_reschedule,
    linked,
    stored,
)

pytestmark = pytest.mark.runtime

GRANT = "rt-a01-504"


def test_eko504_a01_a_held_visit_of_an_archived_customer_is_not_awaiting_decision(
    mirror: Mirror,
) -> None:
    rep = linked(mirror, REP_A, ["rep"], GRANT)
    customer_id = make_customer(rep)
    visit_id = plan(rep, customer_id)
    mirror.run()
    rep = after_the_end(mirror, REP_A, ["rep"])
    archive(rep, customer_id)
    assert read(rep, visit_id)["state"] == "held"
    before = stored(mirror.pg, visit_id)

    response = decide_reschedule(rep, visit_id)

    assert answer(response) == NOT_AWAITING
    assert stored(mirror.pg, visit_id) == before
