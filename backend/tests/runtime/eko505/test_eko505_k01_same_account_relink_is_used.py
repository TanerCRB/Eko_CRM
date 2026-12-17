"""EKO-5-05 K-01 (VIS-8, PRH-3; ADR-0006 *Relinking a different Google account*, the branches
"every confirmed event found" and "some found, the others read directly"; C12, C35; the addendum
draft, sections 1 to 3; C-6 A, C-7 A, C-8 A on #379): after access is lost (a refused refresh,
which expiry and revocation alike are, or an unlink) and the SAME Google account is linked again
under a new grant, an owner with confirmed events gets `held` from the completion, nothing is sent
until the worker's comparison has an outcome, and the comparison uses the link: the status reads
`linked`, every confirmed record not listed is read directly once, and the owner's suspended jobs
reach the calendar with the visits' latest values. Past events over several list pages are found
through the fixed list floor.

Runtime, on real PostgreSQL 18, the OIDC stub and the Google test double with its account model;
every value is synthetic.
"""

from datetime import UTC, datetime, timedelta

import pytest

from tests.runtime.eko201.conftest import Browser
from tests.runtime.eko301.conftest import REP_A
from tests.runtime.eko501.conftest import link_of, status_of
from tests.runtime.eko502.conftest import (
    Mirror,
    body_of,
    cancel,
    edit,
    event_id_of,
    flag,
    jobs_of,
    make_customer,
    plan,
    record,
)
from tests.runtime.eko503.conftest import During, poll, state_of
from tests.runtime.eko505.conftest import (
    HELD,
    LOSSES,
    compare,
    first_link,
    link_answer,
    link_state,
    lose,
    strip_environment_key,
)
from tests.support import google_double as gd

pytestmark = pytest.mark.runtime

GRANT = "rt-eko505-k01"
AGAIN = "rt-eko505-k01-again"
LISTED_AFTER = timedelta(seconds=15)


def held_relink(mirror: Mirror, rep: Browser) -> None:
    answer = link_answer(mirror, rep, AGAIN, GRANT)
    assert (answer.status_code, answer.json()) == (200, HELD), answer.text[:300]


def slow_list(mirror: Mirror) -> During:
    """The application's provider, answering the list `LISTED_AFTER` after it was asked."""
    return During(
        mirror.app.state.calendar_provider,
        "list_events",
        lambda: mirror.clock.advance(seconds=LISTED_AFTER.total_seconds()),
        before=True,
    )


def due_of(job: dict[str, object]) -> datetime:
    return datetime.fromisoformat(str(job["due_at"]))


@pytest.mark.parametrize("loss", LOSSES)
def test_eko505_k01_same_account_relink_with_every_event_found_is_linked(
    mirror: Mirror, loss: str
) -> None:
    rep = mirror.login(REP_A, ["rep"])
    first_link(mirror, rep, GRANT)
    customer = make_customer(rep)
    first = plan(rep, customer)
    second = plan(rep, customer, start=("2026-12-01", "10:00"), end=("2026-12-01", "11:00"))
    removed = plan(rep, customer, start=("2026-12-02", "10:00"), end=("2026-12-02", "11:00"))
    mirror.run()
    cancel(rep, removed)
    mirror.run()
    # An event the application removed itself is not expected in the list (K-01 *Edges*).
    assert (record(mirror.pg, removed) or {}).get("state") == "deleted"
    lose(mirror, rep, REP_A, loss)
    edit(rep, first, start=("2026-11-30", "12:00"), end=("2026-11-30", "13:00"))
    edit(rep, first, start=("2026-11-30", "14:00"), end=("2026-11-30", "15:00"))
    mirror.run()
    mirror.calendar.forget()

    held_relink(mirror, rep)
    assert status_of(rep) == HELD
    compare(mirror)

    assert status_of(rep)["status"] == "linked"
    assert link_state(mirror, REP_A) == "linked"
    assert mirror.calendar.direct_reads() == [], "every confirmed record was listed"
    mirror.run()
    assert body_of(mirror, AGAIN, first)["start"]["dateTime"].startswith("2026-11-30T14:00")
    assert "T12:00:00" not in "\n".join(r.raw for r in mirror.calendar.writes())
    assert (flag(rep, first), flag(rep, second)) == (False, False)
    assert state_of(rep, second) == "planned"


@pytest.mark.parametrize("loss", LOSSES)
def test_eko505_k01_same_account_relink_with_some_events_found_reads_the_others_and_is_linked(
    mirror: Mirror, loss: str
) -> None:
    rep = mirror.login(REP_A, ["rep"])
    first_link(mirror, rep, GRANT)
    customer = make_customer(rep)
    listed = plan(rep, customer)
    unlisted = plan(rep, customer, start=("2026-12-01", "10:00"), end=("2026-12-01", "11:00"))
    mirror.run()
    lose(mirror, rep, REP_A, loss)
    edit(rep, listed, start=("2026-11-30", "12:00"), end=("2026-11-30", "13:00"))
    strip_environment_key(mirror, GRANT, event_id_of(mirror.pg, unlisted))
    mirror.calendar.forget()

    held_relink(mirror, rep)
    compare(mirror)

    assert status_of(rep)["status"] == "linked"
    assert [r.path.rsplit("/", 1)[-1] for r in mirror.calendar.direct_reads()] == [
        event_id_of(mirror.pg, unlisted)
    ], "exactly one direct read, of the record the list did not hold"
    assert state_of(rep, unlisted) == "planned"
    mirror.run()
    assert body_of(mirror, AGAIN, listed)["start"]["dateTime"].startswith("2026-11-30T12:00")
    assert flag(rep, listed) is False


def test_eko505_k01_past_events_over_several_pages_are_all_found(mirror: Mirror) -> None:
    rep = mirror.login(REP_A, ["rep"])
    first_link(mirror, rep, GRANT)
    customer = make_customer(rep)
    visits = [
        plan(rep, customer, start=(day, "10:00"), end=(day, "11:00"))
        for day in ("2026-11-13", "2026-11-14", "2026-11-15")
    ]
    mirror.run()
    assert all((record(mirror.pg, v) or {}).get("state") == "confirmed" for v in visits)
    # Every visit ended more than a day before the relink: outside any poll's window.
    mirror.clock.at = datetime(2026, 11, 20, 8, 0, tzinfo=UTC)
    rep = mirror.login(REP_A, ["rep"])
    lose(mirror, rep, REP_A, "refused-refresh")
    mirror.calendar.page_size = 1
    mirror.calendar.forget()

    held_relink(mirror, rep)
    compare(mirror)

    assert status_of(rep)["status"] == "linked"
    lists = mirror.calendar.lists()
    assert len(lists) == 3, "one page per event"
    from app.domain.calendar_events import COMPARISON_FLOOR

    assert {datetime.fromisoformat(r.params["timeMin"][-1]) for r in lists} == {COMPARISON_FLOOR}
    assert mirror.calendar.direct_reads() == []


def test_eko505_k01_until_the_outcome_the_link_reads_held_and_nothing_is_sent(
    mirror: Mirror,
) -> None:
    rep = mirror.login(REP_A, ["rep"])
    first_link(mirror, rep, GRANT)
    visit_id = plan(rep, make_customer(rep))
    mirror.run()
    lose(mirror, rep, REP_A, "refused-refresh")
    edit(rep, visit_id, start=("2026-11-30", "12:00"), end=("2026-11-30", "13:00"))
    mirror.calendar.forget()
    mirror.double.forget()

    answer = link_answer(mirror, rep, AGAIN, GRANT)
    mirror.run()
    mirror.clock.advance(minutes=3)
    poll(mirror)
    mirror.run()

    assert (answer.status_code, answer.json()) == (200, HELD)
    assert status_of(rep) == HELD
    assert mirror.calendar.all() == [], "nothing is read or sent before the comparison"
    assert mirror.double.refreshes() == []
    assert flag(rep, visit_id) is True
    compare(mirror)
    assert mirror.calendar.writes() == [], "the comparison itself writes nothing"
    assert [r.operation for r in mirror.calendar.all()] == ["list"]
    assert {r.form["refresh_token"] for r in mirror.double.refreshes()} == {AGAIN}
    assert status_of(rep)["status"] == "linked"


def test_eko505_k01_a_relink_of_a_working_link_with_confirmed_events_is_used(
    mirror: Mirror,
) -> None:
    rep = mirror.login(REP_A, ["rep"])
    first_link(mirror, rep, GRANT)
    visit_id = plan(rep, make_customer(rep))
    mirror.run()
    assert link_state(mirror, REP_A) == "linked"

    held_relink(mirror, rep)
    compare(mirror)

    assert status_of(rep)["status"] == "linked"
    edit(rep, visit_id, start=("2026-11-30", "12:00"), end=("2026-11-30", "13:00"))
    mirror.run()
    assert body_of(mirror, AGAIN, visit_id)["start"]["dateTime"].startswith("2026-11-30T12:00")
    assert len(mirror.calendar.live(AGAIN)) == 1


def test_eko505_k01_a_relink_of_a_working_link_makes_every_job_due_at_the_outcome(
    mirror: Mirror,
) -> None:
    """K-01's edge as amended at gate 2 (C-14 A, U-01 on #379): at the outcome "used" of a relink
    of a still-working link, every job of the owner is due at the outcome instant, an already-due
    job included (`Resumed.ALL`, the approved addendum), not only later jobs; the outcome instant
    is read when the comparison ends, not at the start of the worker's pass (Reviewer R-02)."""
    rep = mirror.login(REP_A, ["rep"])
    first_link(mirror, rep, GRANT)
    customer = make_customer(rep)
    overdue = plan(rep, customer)
    retried = plan(rep, customer, start=("2026-12-01", "10:00"), end=("2026-12-01", "11:00"))
    mirror.run()
    mirror.calendar.script["patch"] = [gd.SERVER_ERROR]
    edit(rep, retried, start=("2026-12-01", "12:00"), end=("2026-12-01", "13:00"))
    mirror.run()
    edit(rep, overdue, start=("2026-11-30", "12:00"), end=("2026-11-30", "13:00"))
    mirror.clock.advance(seconds=10)
    held_relink(mirror, rep)
    outcome_at = mirror.clock.now() + LISTED_AFTER
    [overdue_job] = jobs_of(mirror.pg, overdue)
    [retried_job] = jobs_of(mirror.pg, retried)
    assert due_of(overdue_job) < mirror.clock.now() < outcome_at < due_of(retried_job)

    compare(mirror, slow_list(mirror))

    assert link_state(mirror, REP_A) == "linked"
    assert [due_of(job) for job in jobs_of(mirror.pg, overdue) + jobs_of(mirror.pg, retried)] == [
        outcome_at,
        outcome_at,
    ], "every job of the owner due at the outcome, the already-due one included"


@pytest.mark.parametrize("direct_read", ["answered", "failed"])
def test_eko505_k01_a_used_comparison_is_the_links_last_use_only_when_every_read_answered(
    mirror: Mirror, direct_read: str
) -> None:
    """A-03 of the EKO-5-05 implementation report: a comparison every read of which answered is
    the link's last successful use, at the instant the comparison began, as a poll's is (A-06);
    one whose direct read failed uses the link without recording a use."""
    rep = mirror.login(REP_A, ["rep"])
    first_link(mirror, rep, GRANT)
    customer = make_customer(rep)
    plan(rep, customer)
    unlisted = plan(rep, customer, start=("2026-12-01", "10:00"), end=("2026-12-01", "11:00"))
    mirror.run()
    lose(mirror, rep, REP_A, "refused-refresh")
    strip_environment_key(mirror, GRANT, event_id_of(mirror.pg, unlisted))
    held_relink(mirror, rep)
    began_at = mirror.clock.now()
    if direct_read == "failed":
        mirror.calendar.script["get"] = [gd.SERVER_ERROR]

    compare(mirror, slow_list(mirror))

    found = link_of(mirror.pg, REP_A)
    assert found is not None and found["state"] == "linked"
    assert found["last_used_at"] == (began_at if direct_read == "answered" else None)
