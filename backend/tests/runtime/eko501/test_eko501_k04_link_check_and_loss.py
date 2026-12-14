"""EKO-5-01 K-04, server half (ACC-2, VIS-8, PRH-3; ADR-0006 *Token storage*, *Lost access*; the
draft addendum's section 5, ADR-0006-C31; C-2 A): the worker checks each working link at least
every 2 minutes by a refresh; a refresh Google refuses as an invalid grant makes the link "access
lost" and deletes the token; any other failure changes nothing; no status read sends anything to
Google; and the loss changes no visit, note, action or customer.

The worker's calendar step is run at the test's fixed instant; the double records every request.
Runtime, on real PostgreSQL 18, the OIDC stub and the Google test double; every value is
synthetic. The SPA half (the notice on every page) is the frontend's.

EKO-5-03 (Q-7 A; ADR-0006-C31 restated): the worker's calendar poll is the link check. A poll makes
the check's refresh and then lists the calendar, and the Google adapter refreshes again for the
list's own access token, so a successful check is two refreshes and one list request; a refused or
failed refresh stops the poll before the list.
"""

from datetime import timedelta

import pytest

from tests.runtime.eko301.conftest import REP_A, REP_AND_MANAGER, REP_B
from tests.runtime.eko401.conftest import customer, planned_id, visit_body
from tests.runtime.eko404.conftest import body as action_body
from tests.runtime.eko404.conftest import create as create_action
from tests.runtime.eko404.conftest import created_id, own_note
from tests.runtime.eko501.conftest import (
    ACCESS_LOST,
    LINKED,
    NOT_LINKED,
    Links,
    link_of,
    link_rows,
    linked,
    rows_of,
    status_of,
    stored_token,
    unlink,
)
from tests.support import google_double as gd

pytestmark = pytest.mark.runtime

TWO_MINUTES = timedelta(minutes=2)


def test_eko501_k04_worker_marks_a_refused_grant_lost_within_two_minutes(links: Links) -> None:
    rep = links.login(REP_A, ["rep"])
    linked(links, rep, refresh_token="rt-k04-refused")
    made = links.clock.now()
    links.double.refresh_mode = gd.INVALID_GRANT
    links.clock.advance(minutes=2)

    links.worker_step()

    found = link_of(links.pg, REP_A)
    assert found is not None
    assert found["state"] == "access_lost"
    assert found["lost_at"] == made + TWO_MINUTES
    assert found["token"] is None
    assert [r.form.get("refresh_token") for r in links.double.refreshes()] == ["rt-k04-refused"]
    assert status_of(rep) == ACCESS_LOST


def test_eko501_k04_each_working_link_is_checked_at_least_every_two_minutes(
    links: Links,
) -> None:
    rep = links.login(REP_A, ["rep"])
    linked(links, rep)
    made = links.clock.now()
    for round_number in range(1, 4):
        links.clock.advance(minutes=2)
        wait = links.worker_step()
        assert wait is not None and 0 < wait <= TWO_MINUTES.total_seconds()
        assert len(links.double.calendar.lists()) == round_number
        assert len(links.double.refreshes()) == 2 * round_number
        found = link_of(links.pg, REP_A)
        assert found is not None
        assert found["state"] == "linked"
        assert found["last_used_at"] == made + round_number * TWO_MINUTES
    # EKO-5-03 (Q-A4 A): the status read also reports the instant of the last completed poll.
    read_at = (made + 3 * TWO_MINUTES).isoformat().replace("+00:00", "Z")
    assert status_of(rep) == {**LINKED, "last_read_at": read_at}


@pytest.mark.parametrize("mode", [gd.SERVER_ERROR, gd.RATE_LIMIT, gd.DROP])
def test_eko501_k04_failed_check_changes_nothing(links: Links, mode: str) -> None:
    rep = links.login(REP_A, ["rep"])
    linked(links, rep)
    before = link_rows(links.pg)
    links.double.refresh_mode = mode
    links.clock.advance(minutes=2)

    links.worker_step()

    assert len(links.double.refreshes()) == 1
    assert link_rows(links.pg) == before
    assert status_of(rep) == LINKED


def test_eko501_k04_status_read_calls_no_google(links: Links) -> None:
    rep = links.login(REP_A, ["rep"])
    assert status_of(rep) == NOT_LINKED
    linked(links, rep)
    links.double.forget()
    for _ in range(3):
        assert status_of(rep) == LINKED
    links.clock.advance(minutes=1)
    assert status_of(rep) == LINKED
    assert links.double.requests() == []
    assert links.double.calendar.all() == []
    # Contrast: the worker's check is a request the double sees.
    links.clock.advance(minutes=1)
    links.worker_step()
    assert len(links.double.refreshes()) == 2
    assert len(links.double.calendar.lists()) == 1


RECORD_TABLES = ("customer", "customer_contact", "visit", "note", "action", "action_status_change")


def test_eko501_k04_loss_changes_no_record(links: Links) -> None:
    rep = links.login(REP_A, ["rep"])
    owned = customer(rep, "Gospodarstwo K04 501")
    visit = planned_id(rep, visit_body(owned))
    note = own_note(rep, owned, "Notatka K04 501")
    created_id(create_action(rep, action_body(note, "Akcja K04 501")))
    linked(links, rep)
    before = {table: rows_of(links.pg, table) for table in RECORD_TABLES}
    assert all(before[t] for t in ("customer", "visit", "note", "action"))
    links.double.refresh_mode = gd.INVALID_GRANT
    links.clock.advance(minutes=2)

    links.worker_step()

    assert status_of(rep) == ACCESS_LOST
    assert {table: rows_of(links.pg, table) for table in RECORD_TABLES} == before
    shown = rep.send("GET", f"/api/visits/{visit}")
    assert shown.status_code == 200 and shown.json()["state"] == "planned", shown.text[:300]


def test_eko501_k04_only_working_links_are_checked(links: Links) -> None:
    lost, unlinking = links.login(REP_A, ["rep"]), links.login(REP_B, ["rep"])
    working = links.login(REP_AND_MANAGER, ["rep", "manager"])
    linked(links, lost, refresh_token="rt-lost")
    links.double.refresh_mode = gd.INVALID_GRANT
    links.clock.advance(minutes=2)
    links.worker_step()
    assert status_of(lost) == ACCESS_LOST
    links.double.refresh_mode = gd.ACCEPT
    linked(links, unlinking, refresh_token="rt-unlinking")
    links.double.revoke_mode = gd.SERVER_ERROR
    assert unlink(unlinking).status_code == 200
    assert stored_token(links.pg, REP_B) is not None
    linked(links, working, refresh_token="rt-working")
    links.double.forget()
    links.clock.advance(minutes=2)

    links.worker_step()

    assert [r.form.get("refresh_token") for r in links.double.refreshes()] == ["rt-working"] * 2
    assert [r.grant for r in links.double.calendar.lists()] == ["rt-working"]


def test_eko501_k04_edge_relink_while_access_is_lost_removes_the_notice(links: Links) -> None:
    rep = links.login(REP_A, ["rep"])
    linked(links, rep)
    links.double.refresh_mode = gd.INVALID_GRANT
    links.clock.advance(minutes=2)
    links.worker_step()
    other_tab = links.login(REP_A, ["rep"])
    assert status_of(rep) == status_of(other_tab) == ACCESS_LOST
    links.double.refresh_mode = gd.ACCEPT

    linked(links, rep)

    assert status_of(rep) == status_of(other_tab) == LINKED
    assert len(link_rows(links.pg)) == 1


@pytest.mark.parametrize("mode", [gd.SERVER_ERROR, gd.RATE_LIMIT, gd.DROP])
def test_eko501_k04_failed_check_is_not_retried_before_the_check_interval(
    links: Links, mode: str
) -> None:
    """One worker instance across passes, as the running worker holds it: a check that fails
    without a refusal is not retried until the check interval has passed since that attempt,
    and the worker's wait is not cut to its minimum for that link (Reviewer gap, fix round 1)."""
    from app.domain.calendar_link import CHECK_INTERVAL
    from app.services.calendar_link_jobs import MIN_WAIT_SECONDS

    rep = links.login(REP_A, ["rep"])
    linked(links, rep)
    jobs = links.worker_jobs()
    links.double.refresh_mode = mode
    links.clock.advance(minutes=2)
    failed_at = links.clock.now()
    jobs.run_once(failed_at)
    assert len(links.double.refreshes()) == 1

    for seconds in (0.0, 1.0, CHECK_INTERVAL.total_seconds() - 1):
        links.clock.at = failed_at + timedelta(seconds=seconds)
        wait = jobs.run_once(links.clock.now())
        assert len(links.double.refreshes()) == 1, seconds
        assert wait > MIN_WAIT_SECONDS, (seconds, wait)

    links.clock.at = failed_at + CHECK_INTERVAL
    jobs.run_once(links.clock.now())
    assert len(links.double.refreshes()) == 2
    assert status_of(rep) == LINKED


def test_eko501_k04_contrast_a_successful_check_also_waits_the_interval(links: Links) -> None:
    """Contrast: with the same instance, a working check sets the last-used instant and the
    next refresh comes only after the interval, so the failure case above is not passing
    merely because nothing is ever re-checked."""
    from app.domain.calendar_link import CHECK_INTERVAL

    rep = links.login(REP_A, ["rep"])
    linked(links, rep)
    jobs = links.worker_jobs()
    links.clock.advance(minutes=2)
    first = links.clock.now()
    jobs.run_once(first)
    links.clock.at = first + CHECK_INTERVAL - timedelta(seconds=1)
    jobs.run_once(links.clock.now())
    assert len(links.double.calendar.lists()) == 1
    assert len(links.double.refreshes()) == 2
    links.clock.at = first + CHECK_INTERVAL
    jobs.run_once(links.clock.now())
    assert len(links.double.calendar.lists()) == 2
    assert len(links.double.refreshes()) == 4
