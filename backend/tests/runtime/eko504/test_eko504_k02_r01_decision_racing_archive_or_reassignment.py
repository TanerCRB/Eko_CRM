"""EKO-5-04 K-02 edge "customer archived while the visit waits: refused 409 `restore it first`" and
K-05 (the decision's customer condition), under a race; Reviewer finding R-01 of round 1. A
reschedule decision on an ended Awaiting-decision visit V, racing an archive or a reassignment of
V's customer, is judged on the customer as that operation commits it: refused 409 `restore it
first` after the archive, 403 `not permitted` after the reassignment away (the answer of
ADR-0003-C44 for a visit the caller reads but may not change), with V, its records and the double
untouched. The archive and the reassignment never select V, as it has ended, so only a lock on
the customer row they write can serialise the decision with them.

The race is made deterministic on the real operations: a later visit W of the same customer is
held by a test transaction, so the archive (or reassignment) has written (or locked) the customer
row and then waits on W inside its own transaction; the decision starts only then, and W is
released once the decision has answered or waits on a row lock too. Contrast, one element changed
(the customer): a decision on the rep's visit of another customer during the same held archive is
accepted without waiting.

Runtime, on real PostgreSQL 18, the OIDC stub and the Google test double; every value is synthetic.
"""

import pytest

from tests.runtime.eko301.conftest import MANAGER, REP_A, REP_B
from tests.runtime.eko502.conftest import Mirror, make_customer, plan, records
from tests.runtime.eko503.conftest import state_of
from tests.runtime.eko504.conftest import (
    NOT_PERMITTED,
    RESTORE_FIRST,
    after_the_end,
    answer,
    behind,
    decide_reschedule,
    deleted_in_google,
    drain,
    linked,
    record_rows,
    requests_naming,
    visit_row,
)

pytestmark = pytest.mark.runtime

GRANT = "rt-r01-504"
# Later than the clock after the default visit's end, so the archive and the reassignment write W.
LATER = (("2026-12-03", "10:00"), ("2026-12-03", "11:00"))


def test_eko504_k02_r01_a_reschedule_decision_racing_an_archive_is_refused_restore_it_first(
    mirror: Mirror,
) -> None:
    rep = linked(mirror, REP_A, ["rep"], GRANT)
    customer_id = make_customer(rep)
    v, _ = deleted_in_google(mirror, rep, GRANT, customer_id)
    rep = after_the_end(mirror, REP_A, ["rep"])
    w = plan(rep, customer_id, start=LATER[0], end=LATER[1])
    manager = mirror.login(MANAGER, ["manager"])
    visit_before, records_before = visit_row(mirror.pg, v), record_rows(mirror.pg, v)

    archived, decided, waited = behind(
        mirror.pg,
        w,
        lambda: manager.send("POST", f"/api/customers/{customer_id}/archive"),
        lambda: decide_reschedule(rep, v),
    )

    assert archived.status_code == 200, archived.text[:300]
    assert answer(decided) == RESTORE_FIRST
    assert waited is True
    assert visit_row(mirror.pg, v) == visit_before
    assert record_rows(mirror.pg, v) == records_before
    assert state_of(rep, v) == "awaiting_decision"
    drain(mirror)
    assert requests_naming(mirror.calendar, v) == []


def test_eko504_k05_r01_a_reschedule_decision_racing_a_reassignment_away_is_not_permitted(
    mirror: Mirror,
) -> None:
    rep = linked(mirror, REP_A, ["rep"], GRANT)
    customer_id = make_customer(rep)
    v, _ = deleted_in_google(mirror, rep, GRANT, customer_id)
    rep = after_the_end(mirror, REP_A, ["rep"])
    w = plan(rep, customer_id, start=LATER[0], end=LATER[1])
    mirror.login(REP_B, ["rep"])
    manager = mirror.login(MANAGER, ["manager"])
    visit_before, records_before = visit_row(mirror.pg, v), record_rows(mirror.pg, v)

    reassigned, decided, waited = behind(
        mirror.pg,
        w,
        lambda: manager.send(
            "POST",
            "/api/customers/reassign",
            json={"customer_ids": [customer_id], "target": REP_B},
        ),
        lambda: decide_reschedule(rep, v),
    )

    assert reassigned.status_code == 204, reassigned.text[:300]
    assert answer(decided) == NOT_PERMITTED
    assert waited is True
    assert visit_row(mirror.pg, v) == visit_before
    assert record_rows(mirror.pg, v) == records_before
    drain(mirror)
    assert requests_naming(mirror.calendar, v) == []


def test_eko504_k02_r01_contrast_a_decision_on_another_customers_visit_does_not_wait(
    mirror: Mirror,
) -> None:
    rep = linked(mirror, REP_A, ["rep"], GRANT)
    archived_customer = make_customer(rep)
    other_customer = make_customer(rep)
    v, old_id = deleted_in_google(mirror, rep, GRANT, other_customer)
    rep = after_the_end(mirror, REP_A, ["rep"])
    w = plan(rep, archived_customer, start=LATER[0], end=LATER[1])
    manager = mirror.login(MANAGER, ["manager"])

    archived, decided, waited = behind(
        mirror.pg,
        w,
        lambda: manager.send("POST", f"/api/customers/{archived_customer}/archive"),
        lambda: decide_reschedule(rep, v),
    )

    assert archived.status_code == 200, archived.text[:300]
    assert decided.status_code == 200, decided.text[:300]
    assert (decided.json()["state"], decided.json()["moved"]) == ("planned", True)
    assert waited is False
    drain(mirror)
    [_, created] = records(mirror.pg, v)
    assert created["event_id"] != old_id
    assert [r.body["id"] for r in requests_naming(mirror.calendar, v)] == [created["event_id"]]
