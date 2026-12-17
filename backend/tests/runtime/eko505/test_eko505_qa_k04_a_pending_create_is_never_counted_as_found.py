"""EKO-5-05 K-04, QA addition (C24; the addendum draft, section 2: "A pending record is neither
compared nor read directly"): a create whose answer was lost stays pending even though Google holds
its event; at a relink that event, listed with its marker, does not count as one of the owner's
events found. An owner whose only confirmed event is gone from the calendar therefore stays held
(the K-05 "none found" answer), with no direct read and no prompt, even though the pending create's
event is listed. Contrast: the same relink with the confirmed event still in the calendar is used.

`test_eko505_k04_an_unconfirmed_create_is_never_counted_as_deleted` removes the pending create's
event from the calendar, so a comparison that counted pending records as found decided the same
way and stayed green (M-EKO-5-05-08a survived there).

Runtime, on real PostgreSQL 18, the OIDC stub and the Google test double with its account model;
every value is synthetic.
"""

import pytest

from tests.runtime.eko301.conftest import REP_A
from tests.runtime.eko502.conftest import Mirror, event_id_of, make_customer, plan, record
from tests.runtime.eko503.conftest import awaiting, state_of
from tests.runtime.eko505.conftest import HELD, compare, first_link, link_answer, link_state, lose
from tests.support import google_double as gd

pytestmark = pytest.mark.runtime

GRANT = "rt-eko505-qa-k04"
AGAIN = "rt-eko505-qa-k04-again"


@pytest.mark.parametrize("confirmed_event", ["removed", "kept"])
def test_eko505_qa_k04_a_listed_pending_create_does_not_count_as_found(
    mirror: Mirror, confirmed_event: str
) -> None:
    rep = mirror.login(REP_A, ["rep"])
    first_link(mirror, rep, GRANT)
    customer = make_customer(rep)
    confirmed = plan(rep, customer)
    mirror.run()
    assert (record(mirror.pg, confirmed) or {}).get("state") == "confirmed"
    # A create carried out by Google whose answer was lost: its event is in the calendar, with
    # this environment's marker, and its record stays pending.
    mirror.calendar.script["insert"] = [gd.STORE_AND_DROP]
    pending = plan(rep, customer, start=("2026-12-01", "10:00"), end=("2026-12-01", "11:00"))
    mirror.run()
    assert (record(mirror.pg, pending) or {}).get("state") == "pending"
    assert event_id_of(mirror.pg, pending) in mirror.calendar.live(GRANT)
    lose(mirror, rep, REP_A, "refused-refresh")
    confirmed_id = event_id_of(mirror.pg, confirmed)
    if confirmed_event == "removed":
        mirror.calendar.remove(GRANT, confirmed_id)
    mirror.calendar.forget()

    answer = link_answer(mirror, rep, AGAIN, GRANT)
    assert (answer.status_code, answer.json()) == (200, HELD)
    compare(mirror)

    assert [r.operation for r in mirror.calendar.all()] == ["list"]
    assert awaiting(mirror, confirmed) is False
    assert (state_of(rep, confirmed), state_of(rep, pending)) == ("planned", "planned")
    if confirmed_event == "removed":
        assert link_state(mirror, REP_A) == "held_unused", "a pending record is never found"
    else:
        assert link_state(mirror, REP_A) == "linked"
