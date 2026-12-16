"""EKO-5-05 K-05 (C-1 A and C-2 A on #379, the interim kept until EKO-5-09 and EKO-5-06; ADR-0006
*Relinking a different Google account* "none found", *Ownership*; the addendum draft, sections 2
and 3): a relink whose calendar holds none of the owner's own confirmed events (an empty calendar,
only hand-made twins, only another environment's events, an event under a stored identifier
without that visit's marker) stays held unused after exactly one list, with no direct read, no
write, no visit change and no prompt over several poll intervals, its jobs suspended and its visits
flagged. Another owner's recorded event in the relinked calendar neither counts as found nor holds
the link, and it, that owner's link row and jobs are byte-equal afterwards.

Runtime, on real PostgreSQL 18, the OIDC stub and the Google test double with its account model;
every value is synthetic.
"""

from typing import Any

import pytest

from tests.runtime.eko301.conftest import REP_A, REP_B
from tests.runtime.eko501.conftest import link_of, status_of
from tests.runtime.eko502.conftest import (
    Mirror,
    edit,
    event_id_of,
    flag,
    jobs_of,
    make_customer,
    plan,
)
from tests.runtime.eko503.conftest import awaiting, poll, state_of, wall
from tests.runtime.eko505.conftest import (
    HELD,
    compare,
    comparison_jobs,
    first_link,
    link_answer,
    link_state,
    lose,
)

pytestmark = pytest.mark.runtime

GRANT_A = "rt-eko505-k05-a"
AGAIN_A = "rt-eko505-k05-a-again"
GRANT_B = "rt-eko505-k05-b"
ELSEWHERE = "rt-eko505-k05-elsewhere"
NONE_FOUND = ("empty", "twins", "other-environment", "identifier-without-the-marker")


def owner_a_lost(mirror: Mirror) -> tuple[Any, str]:
    rep = mirror.login(REP_A, ["rep"])
    first_link(mirror, rep, GRANT_A)
    visit_id = plan(rep, make_customer(rep, "Gospodarstwo A 505"))
    mirror.run()
    lose(mirror, rep, REP_A, "refused-refresh")
    edit(rep, visit_id, start=("2026-11-30", "12:00"), end=("2026-11-30", "13:00"))
    mirror.run()
    return rep, visit_id


def furnish(mirror: Mirror, case: str, event_id: str) -> None:
    """The calendar of the account the relink reaches, holding none of A's events."""
    body = {
        "summary": "Wizyta: Gospodarstwo A 505",
        "location": "ul. Polna 5",
        "start": wall("2026-11-30T10:00:00+01:00"),
        "end": wall("2026-11-30T11:00:00+01:00"),
    }
    mirror.calendar.leaky = case != "empty"
    if case == "twins":
        mirror.calendar.plant(ELSEWHERE, "twin0000000001", body)
    elif case == "other-environment":
        private = {"eko_visit": "other-env:0", "eko_env": "other-env"}
        mirror.calendar.plant(
            ELSEWHERE, "otherenv000001", {**body, "extendedProperties": {"private": private}}
        )
    elif case == "identifier-without-the-marker":
        mirror.calendar.plant(ELSEWHERE, event_id, body)


@pytest.mark.parametrize("case", NONE_FOUND)
def test_eko505_k05_a_relink_to_an_account_holding_none_of_the_owners_events_stays_held(
    mirror: Mirror, case: str
) -> None:
    rep, visit_id = owner_a_lost(mirror)
    furnish(mirror, case, event_id_of(mirror.pg, visit_id))
    mirror.calendar.forget()
    mirror.double.forget()

    answer = link_answer(mirror, rep, AGAIN_A, ELSEWHERE)
    compare(mirror)

    assert (answer.status_code, answer.json()) == (200, HELD)
    assert status_of(rep) == HELD
    assert link_state(mirror, REP_A) == "held_unused"
    assert comparison_jobs(mirror) == [], "no further comparison until a relink or an unlink"
    for _ in range(4):
        mirror.clock.advance(minutes=2)
        poll(mirror)
        compare(mirror)
        mirror.run()
    assert [r.operation for r in mirror.calendar.all()] == ["list"]
    assert mirror.calendar.writes() == [] and mirror.calendar.direct_reads() == []
    assert state_of(rep, visit_id) == "planned"
    assert awaiting(mirror, visit_id) is False
    assert jobs_of(mirror.pg, visit_id) != [], "suspended, not discarded"
    assert flag(rep, visit_id) is True


@pytest.mark.parametrize("calendar_holds", ["only-b", "a-and-b"])
def test_eko505_k05_another_owners_event_neither_holds_nor_counts(
    mirror: Mirror, calendar_holds: str
) -> None:
    rep_b = mirror.login(REP_B, ["rep"])
    first_link(mirror, rep_b, GRANT_B)
    visit_b = plan(rep_b, make_customer(rep_b, "Gospodarstwo B 505"))
    mirror.run()
    event_b = event_id_of(mirror.pg, visit_b)
    rep_a, visit_a = owner_a_lost(mirror)
    if calendar_holds == "only-b":
        account = GRANT_B
    else:
        # A's own calendar, which also holds B's recorded event, copied as is.
        account = GRANT_A
        stored = mirror.calendar.of(GRANT_B)[event_b]
        mirror.calendar.of(GRANT_A)[event_b] = type(stored)(
            dict(stored.body), stored.etag, stored.updated, stored.status
        )
    snapshot = mirror.calendar.snapshot(account)
    copy = mirror.calendar.of(account).get(event_b)
    held_copy = None if copy is None else (dict(copy.body), copy.etag, copy.updated, copy.status)
    link_b, jobs_b = link_of(mirror.pg, REP_B), jobs_of(mirror.pg, visit_b)
    mirror.calendar.forget()

    answer = link_answer(mirror, rep_a, AGAIN_A, account)
    assert (answer.status_code, answer.json()) == (200, HELD)
    compare(mirror)

    assert mirror.calendar.direct_reads(event_b) == []
    if calendar_holds == "only-b":
        assert link_state(mirror, REP_A) == "held_unused"
        assert mirror.calendar.direct_reads() == []
        assert mirror.calendar.snapshot(account) == snapshot
    else:
        assert link_state(mirror, REP_A) == "linked"
        mirror.run()
        copied = mirror.calendar.of(GRANT_A)[event_b]
        assert (copied.body, copied.etag, copied.updated, copied.status) == held_copy
        assert [r for r in mirror.calendar.writes() if event_b in r.wire()] == []
    assert link_of(mirror.pg, REP_B) == link_b
    assert jobs_of(mirror.pg, visit_b) == jobs_b
    assert state_of(rep_b, visit_b) == "planned"
    assert state_of(rep_a, visit_a) == "planned"
