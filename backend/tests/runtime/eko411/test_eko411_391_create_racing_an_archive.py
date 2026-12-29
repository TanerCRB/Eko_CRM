"""#391: a visit create racing an archive of its customer is serialised with it. An archive that
came first makes the create wait and answer 409 `restore it first`, storing nothing; a create that
came first makes the archive wait, and the archive then cancels the new visit. Contrast, one element
changed (the customer): a create for another customer does not wait.

Runtime, on real PostgreSQL 18; every value is synthetic.
"""

import pytest

from tests.runtime.eko301.conftest import MANAGER, REP_A
from tests.runtime.eko401.conftest import VISITS, visit_body
from tests.runtime.eko411.conftest import (
    HOLD_EVENT_INSERTS,
    HOLD_VISIT,
    archive_call,
    interleaved,
    visits_of,
)
from tests.runtime.eko502.conftest import Mirror, make_customer, plan
from tests.runtime.eko504.conftest import RESTORE_FIRST, answer

pytestmark = pytest.mark.runtime

NEW = {"start": ("2026-12-04", "10:00"), "end": ("2026-12-04", "11:00")}


def test_391_a_create_waits_for_an_archive_in_flight_and_is_refused(mirror: Mirror) -> None:
    rep = mirror.login(REP_A, ["rep"])
    customer_id = make_customer(rep)
    held = plan(rep, customer_id)
    manager = mirror.login(MANAGER, ["manager"])

    archived, created, waited = interleaved(
        mirror.pg,
        HOLD_VISIT,
        (held,),
        lambda: archive_call(manager, customer_id),
        lambda: rep.send("POST", VISITS, json=visit_body(customer_id, **NEW)),
    )

    assert archived.status_code == 200, archived.text[:300]
    assert answer(created) == RESTORE_FIRST
    assert waited is True
    assert visits_of(mirror.pg, customer_id) == [(held, True)]


def test_391_an_archive_waits_for_a_create_in_flight_and_cancels_its_visit(mirror: Mirror) -> None:
    rep = mirror.login(REP_A, ["rep"])
    customer_id = make_customer(rep)
    manager = mirror.login(MANAGER, ["manager"])

    created, archived, waited = interleaved(
        mirror.pg,
        HOLD_EVENT_INSERTS,
        (),
        lambda: rep.send("POST", VISITS, json=visit_body(customer_id, **NEW)),
        lambda: archive_call(manager, customer_id),
    )

    assert created.status_code == 201, created.text[:300]
    assert archived.status_code == 200, archived.text[:300]
    assert waited is True
    assert visits_of(mirror.pg, customer_id) == [(created.json()["id"], True)]


def test_391_contrast_a_create_for_another_customer_does_not_wait(mirror: Mirror) -> None:
    rep = mirror.login(REP_A, ["rep"])
    archived_customer = make_customer(rep)
    other_customer = make_customer(rep)
    held = plan(rep, archived_customer)
    manager = mirror.login(MANAGER, ["manager"])

    archived, created, waited = interleaved(
        mirror.pg,
        HOLD_VISIT,
        (held,),
        lambda: archive_call(manager, archived_customer),
        lambda: rep.send("POST", VISITS, json=visit_body(other_customer, **NEW)),
    )

    assert archived.status_code == 200, archived.text[:300]
    assert created.status_code == 201, created.text[:300]
    assert waited is False
    assert visits_of(mirror.pg, other_customer) == [(created.json()["id"], False)]
