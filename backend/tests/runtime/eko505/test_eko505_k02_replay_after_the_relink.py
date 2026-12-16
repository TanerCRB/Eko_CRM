"""EKO-5-05 K-02 (VIS-8; ADR-0006 *Retry* "While access is lost", *Conflict rule*, *Read before
write*, *Lost access*, *No second event*; C9, C18, C24; the addendum draft, sections 3 and 4; C-3
A, C-7 A on #379): once a same-account relink is used, the changes made in the application during
the loss reach the calendar in queue order with the latest data, only after the comparison's list
of the owner's calendar; a Google change made later than the application's during the loss wins,
an earlier one loses and a tie goes to the application; a create that never reached Google is
created once, never read directly; cancellations and archivings made during the loss delete their
events; no visit gets a second event; and a removal recorded as not carried out is attempted at
the relink, not after 24 hours.

The backend clock is fixed; the double's `updated` instant is set per case against the commit of
the application's change. Runtime, on real PostgreSQL 18, the OIDC stub and the Google test double
with its account model; every value is synthetic.
"""

from datetime import timedelta
from typing import Any

import pytest

from tests.runtime.eko301.conftest import REP_A
from tests.runtime.eko502.conftest import (
    ENVIRONMENT,
    Mirror,
    archive,
    body_of,
    cancel,
    edit,
    event_id_of,
    jobs_of,
    make_customer,
    plan,
    record,
    stored_flag,
)
from tests.runtime.eko503.conftest import During, state_of, stored_times, wall
from tests.runtime.eko505.conftest import (
    HELD,
    compare,
    comparisons,
    first_link,
    link_answer,
    lose,
)
from tests.support import google_double as gd

pytestmark = pytest.mark.runtime

GRANT = "rt-eko505-k02"
AGAIN = "rt-eko505-k02-again"
WRITES = ("insert", "patch", "delete")
GOOGLE_START = wall("2026-11-30T15:00:00+01:00")
GOOGLE_END = wall("2026-11-30T16:00:00+01:00")
APP_UTC = "2026-11-30T11:00:00+00:00"
GOOGLE_UTC = "2026-11-30T14:00:00+00:00"
OFFSETS = {"google-later": timedelta(seconds=1), "app-later": timedelta(seconds=-1),
           "tie": timedelta(0)}  # fmt: skip
WINNER = {"google-later": "google", "app-later": "app", "tie": "app"}
DEC_1, DEC_1_END = ("2026-12-01", "10:00"), ("2026-12-01", "11:00")
DEC_2, DEC_2_END = ("2026-12-02", "10:00"), ("2026-12-02", "11:00")


def relink(mirror: Mirror, rep: Any) -> None:
    answer = link_answer(mirror, rep, AGAIN, GRANT)
    assert (answer.status_code, answer.json()) == (200, HELD), answer.text[:300]
    compare(mirror)


def loss_with_changes(mirror: Mirror) -> dict[str, str]:
    """An owner with confirmed events loses access by a refused refresh and, during the loss,
    moves one visit twice, cancels one, plans a new one and archives a customer with a visit."""
    rep = mirror.login(REP_A, ["rep"])
    first_link(mirror, rep, GRANT)
    customer = make_customer(rep)
    archived_customer = make_customer(rep, "Gospodarstwo Archiwalne 505")
    visits = {
        "moved": plan(rep, customer),
        "cancelled": plan(rep, customer, start=DEC_1, end=DEC_1_END),
        "archived": plan(rep, archived_customer, start=DEC_2, end=DEC_2_END),
    }
    mirror.run()
    assert all((record(mirror.pg, v) or {}).get("state") == "confirmed" for v in visits.values())
    lose(mirror, rep, REP_A, "refused-refresh")
    mirror.calendar.forget()
    edit(rep, visits["moved"], start=("2026-11-30", "12:00"), end=("2026-11-30", "13:00"))
    edit(rep, visits["moved"], start=("2026-11-30", "14:00"), end=("2026-11-30", "15:00"))
    cancel(rep, visits["cancelled"])
    visits["created"] = plan(rep, customer, start=("2026-12-03", "10:00"),
                             end=("2026-12-03", "11:00"))  # fmt: skip
    archive(rep, archived_customer)
    mirror.run()
    assert mirror.calendar.writes() == []
    mirror.calendar.forget()
    relink(mirror, rep)
    mirror.run()
    return visits


def test_eko505_k02_no_replayed_write_precedes_the_read_of_the_calendar(mirror: Mirror) -> None:
    visits = loss_with_changes(mirror)

    log = [r.operation for r in mirror.calendar.all() if r.grant == AGAIN]
    assert "list" in log and any(op in WRITES for op in log), log
    first_write = min(i for i, op in enumerate(log) if op in WRITES)
    assert log.index("list") < first_write, log
    assert body_of(mirror, AGAIN, visits["moved"])["start"]["dateTime"].startswith(
        "2026-11-30T14:00"
    )
    sent = "\n".join(r.raw for r in mirror.calendar.writes())
    assert "T12:00:00" not in sent, "never an older value"
    for gone in ("cancelled", "archived"):
        stored = mirror.calendar.of(AGAIN)[event_id_of(mirror.pg, visits[gone])]
        assert stored.status == "cancelled", gone
    assert len(mirror.calendar.all("insert")) == 1
    for visit_id in visits.values():
        assert jobs_of(mirror.pg, visit_id) == [], visit_id
        assert stored_flag(mirror.pg, visit_id) is False, visit_id


def test_eko505_k02_no_visit_gets_a_second_event(mirror: Mirror) -> None:
    visits = loss_with_changes(mirror)
    # A second relink completed back to back: nothing runs twice.
    rep = mirror.login(REP_A, ["rep"])
    answer = link_answer(mirror, rep, AGAIN + "-2", GRANT)
    assert (answer.status_code, answer.json()) == (200, HELD)
    compare(mirror)
    mirror.run()

    live = mirror.calendar.live(AGAIN)
    for name in ("moved", "created"):
        identifier = event_id_of(mirror.pg, visits[name])
        assert identifier in live, name
    counted: dict[str, int] = {}
    for stored in live.values():
        private = (stored.body.get("extendedProperties") or {}).get("private") or {}
        for value in private.values():
            if str(value).startswith(f"{ENVIRONMENT}:"):
                counted[str(value)] = counted.get(str(value), 0) + 1
    assert counted == {
        f"{ENVIRONMENT}:{visits['moved']}": 1,
        f"{ENVIRONMENT}:{visits['created']}": 1,
    }
    assert len(mirror.calendar.all("insert")) == 1


def test_eko505_k02_a_create_that_never_reached_google_is_created_not_read(
    mirror: Mirror,
) -> None:
    rep = mirror.login(REP_A, ["rep"])
    first_link(mirror, rep, GRANT)
    customer = make_customer(rep)
    plan(rep, customer)
    mirror.run()
    lose(mirror, rep, REP_A, "refused-refresh")
    created = plan(rep, customer, start=("2026-12-01", "10:00"), end=("2026-12-01", "11:00"))
    identifier = event_id_of(mirror.pg, created)
    mirror.calendar.forget()

    relink(mirror, rep)

    assert mirror.calendar.direct_reads(identifier) == []
    mirror.run()
    assert mirror.calendar.direct_reads(identifier) == []
    assert [r.operation for r in mirror.calendar.all() if identifier in r.wire()] == ["insert"]
    assert state_of(rep, created) == "planned"
    assert (record(mirror.pg, created) or {}).get("state") == "confirmed"


@pytest.mark.parametrize("case", sorted(OFFSETS))
def test_eko505_k02_a_later_google_change_made_during_the_loss_wins(
    mirror: Mirror, case: str
) -> None:
    rep = mirror.login(REP_A, ["rep"])
    first_link(mirror, rep, GRANT)
    visit_id = plan(rep, make_customer(rep))
    mirror.run()
    event_id = event_id_of(mirror.pg, visit_id)
    lose(mirror, rep, REP_A, "refused-refresh")
    mirror.clock.advance(minutes=1)
    committed = mirror.clock.now()
    edit(rep, visit_id, start=("2026-11-30", "12:00"), end=("2026-11-30", "13:00"))
    mirror.calendar.edit(
        GRANT, event_id, start=GOOGLE_START, end=GOOGLE_END, at=committed + OFFSETS[case]
    )
    mirror.clock.advance(minutes=1)
    mirror.calendar.forget()

    relink(mirror, rep)
    mirror.run()

    patched = "\n".join(r.raw for r in mirror.calendar.all("patch"))
    start = mirror.calendar.of(AGAIN)[event_id].body["start"]
    if WINNER[case] == "google":
        assert stored_times(mirror, visit_id)[0].isoformat() == GOOGLE_UTC
        assert start == GOOGLE_START
        assert "T12:00:00" not in patched, "no write carries the application's times"
    else:
        assert stored_times(mirror, visit_id)[0].isoformat() == APP_UTC
        assert start["dateTime"].startswith("2026-11-30T12:00")
    assert jobs_of(mirror.pg, visit_id) == []


def test_eko505_k02_removals_not_carried_out_are_attempted_at_the_relink(mirror: Mirror) -> None:
    rep = mirror.login(REP_A, ["rep"])
    first_link(mirror, rep, GRANT)
    customer = make_customer(rep)
    kept = plan(rep, customer)
    refused = plan(rep, customer, start=("2026-12-01", "10:00"), end=("2026-12-01", "11:00"))
    mirror.run()
    mirror.calendar.modes["delete"] = gd.FORBIDDEN
    cancel(rep, refused)
    mirror.run()
    mirror.calendar.modes["delete"] = gd.ACCEPT
    assert (record(mirror.pg, refused) or {}).get("state") == "removal_not_carried_out"
    lose(mirror, rep, REP_A, "refused-refresh")
    mirror.clock.advance(minutes=5)
    mirror.calendar.forget()

    relink(mirror, rep)
    mirror.run()

    identifier = event_id_of(mirror.pg, refused)
    assert [r.operation for r in mirror.calendar.all("delete") if identifier in r.path] == [
        "delete"
    ], "attempted at the relink, not after 24 hours"
    assert mirror.calendar.of(AGAIN)[identifier].status == "cancelled"
    assert (record(mirror.pg, refused) or {}).get("state") == "deleted"
    assert state_of(rep, kept) == "planned"


def test_eko505_k02_a_change_committed_during_the_comparison_runs_after_the_earlier_jobs(
    mirror: Mirror,
) -> None:
    rep = mirror.login(REP_A, ["rep"])
    first_link(mirror, rep, GRANT)
    visit_id = plan(rep, make_customer(rep))
    mirror.run()
    lose(mirror, rep, REP_A, "refused-refresh")
    edit(rep, visit_id, start=("2026-11-30", "12:00"), end=("2026-11-30", "13:00"))
    answer = link_answer(mirror, rep, AGAIN, GRANT)
    assert (answer.status_code, answer.json()) == (200, HELD)
    mirror.calendar.forget()

    def meanwhile() -> None:
        edit(rep, visit_id, start=("2026-11-30", "14:00"), end=("2026-11-30", "15:00"))
        mirror.run()

    racing = During(mirror.app.state.calendar_provider, "list_events", meanwhile)
    runner = comparisons(mirror, racing)
    assert runner is not None, "the worker's comparison exists"
    runner.run_once(mirror.clock.now())
    assert [r.operation for r in mirror.calendar.all()] == ["list"], "suspended while compared"
    mirror.run()

    assert body_of(mirror, AGAIN, visit_id)["start"]["dateTime"].startswith("2026-11-30T14:00")
    assert jobs_of(mirror.pg, visit_id) == []
    assert stored_flag(mirror.pg, visit_id) is False
