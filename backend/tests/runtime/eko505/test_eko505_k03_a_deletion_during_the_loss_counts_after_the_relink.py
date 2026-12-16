"""EKO-5-05 K-03 (VIS-11; ADR-0006 *Relinking a different Google account* "read directly by its
identifier, as polling does", *Lost access*; the EKO-5-03 rule that only "deleted or absent under a
working link" counts; the addendum draft, section 3): an event the rep really deleted in Google
during the loss gives its visit Awaiting decision once the relink's comparison has read it, and
never before: while access is lost nothing is listed or read, no visit changes and no prompt is
raised. Contrast: the same event left live gives nothing. A visit no longer Planned, and a visit
already Awaiting decision, are not read and stay as they were.

Runtime, on real PostgreSQL 18, the OIDC stub and the Google test double with its account model;
every value is synthetic.
"""

from typing import Any

import pytest

from tests.runtime.eko301.conftest import MANAGER, REP_A
from tests.runtime.eko502.conftest import (
    Mirror,
    cancel,
    event_id_of,
    jobs_of,
    make_customer,
    plan,
    record,
)
from tests.runtime.eko503.conftest import awaiting, poll, state_of
from tests.runtime.eko505.conftest import (
    HELD,
    compare,
    first_link,
    link_answer,
    link_state,
    lose,
)

pytestmark = pytest.mark.runtime

GRANT = "rt-eko505-k03"
AGAIN = "rt-eko505-k03-again"


def two_mirrored(mirror: Mirror) -> tuple[Any, str, str]:
    rep = mirror.login(REP_A, ["rep"])
    first_link(mirror, rep, GRANT)
    customer = make_customer(rep)
    kept = plan(rep, customer)
    deleted = plan(rep, customer, start=("2026-12-01", "10:00"), end=("2026-12-01", "11:00"))
    mirror.run()
    return rep, kept, deleted


@pytest.mark.parametrize("in_google", ["deleted", "left-live"])
def test_eko505_k03_an_event_deleted_during_the_loss_is_awaiting_decision_after_the_relink(
    mirror: Mirror, in_google: str
) -> None:
    rep, kept, deleted = two_mirrored(mirror)
    manager = mirror.login(MANAGER, ["manager"])
    lose(mirror, rep, REP_A, "refused-refresh")
    if in_google == "deleted":
        mirror.calendar.cancel(GRANT, event_id_of(mirror.pg, deleted))
    mirror.calendar.forget()

    # While the loss lasts: nothing listed or read, every visit Planned, no prompt.
    for _ in range(3):
        mirror.clock.advance(minutes=2)
        poll(mirror)
        mirror.run()
    assert mirror.calendar.all() == []
    for visit_id in (kept, deleted):
        assert state_of(rep, visit_id) == "planned"
        assert awaiting(mirror, visit_id) is False

    answer = link_answer(mirror, rep, AGAIN, GRANT)
    assert (answer.status_code, answer.json()) == (200, HELD)
    compare(mirror)

    assert link_state(mirror, REP_A) == "linked"
    # Listed, it needs no direct read; missing from the list, it is read directly once.
    reads = 1 if in_google == "deleted" else 0
    assert len(mirror.calendar.direct_reads(event_id_of(mirror.pg, deleted))) == reads
    expected = "awaiting_decision" if in_google == "deleted" else "planned"
    assert state_of(rep, deleted) == expected
    assert state_of(manager, deleted) == expected  # in every visit read
    listed = {v["id"]: v["state"] for v in rep.send("GET", "/api/visits").json()["items"]}
    assert listed[deleted] == expected
    assert state_of(rep, kept) == "planned"
    mirror.run()
    assert len(mirror.calendar.all("insert")) == 0, "no second event"


def test_eko505_k03_a_visit_no_longer_planned_is_not_read_and_takes_no_prompt(
    mirror: Mirror,
) -> None:
    rep, kept, cancelled = two_mirrored(mirror)
    lose(mirror, rep, REP_A, "refused-refresh")
    cancel(rep, cancelled)
    identifier = event_id_of(mirror.pg, cancelled)
    mirror.calendar.cancel(GRANT, identifier)
    mirror.calendar.forget()

    answer = link_answer(mirror, rep, AGAIN, GRANT)
    assert (answer.status_code, answer.json()) == (200, HELD)
    compare(mirror)
    assert mirror.calendar.direct_reads(identifier) == [], "the comparison reads no such record"
    mirror.run()

    assert state_of(rep, cancelled) == "cancelled"
    assert awaiting(mirror, cancelled) is False
    # The application's cancellation wins: its deletion answered "already gone" is done.
    assert (record(mirror.pg, cancelled) or {}).get("state") == "deleted"
    assert jobs_of(mirror.pg, cancelled) == []
    assert state_of(rep, kept) == "planned"
