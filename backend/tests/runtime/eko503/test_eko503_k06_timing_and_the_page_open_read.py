"""EKO-5-03 K-06, backend half (VIS-6; ADR-0006 *Change detection*, ADR-0006-C7; the draft addendum,
section 6, Q-A3 A, Q-A4 A): each working link is listed at least every 2 minutes and a Google change
reaches the visit within 5 minutes; the page-open request asks the worker for an immediate read of
the caller's own calendar, needs `rep`, takes no subject, and starts at most one read per owner in
any 30 seconds, whatever the number of sessions; the link-status read reports the instant of the
last completed read. The SPA half (which screens send it) is the frontend's.

Runtime, on real PostgreSQL 18, the OIDC stub and the Google test double; every value is synthetic.
"""

import threading
from datetime import datetime
from typing import Any

import httpx
import pytest

from tests.runtime.eko301.conftest import ADMINISTRATOR, MANAGER, REP_A, REP_B
from tests.runtime.eko501.conftest import unlink
from tests.runtime.eko502.conftest import Mirror
from tests.runtime.eko503.conftest import (
    During,
    link_status,
    mirrored,
    poll,
    polls,
    queue_rows,
    request_read,
    stored_times,
    wall,
)
from tests.support import google_double as gd

pytestmark = pytest.mark.runtime

GRANT_A = "rt-k06-503-rep-a"
GRANT_B = "rt-k06-503-rep-b"
NOT_PERMITTED = (403, {"detail": "not permitted"})
MOVED_UTC = "2026-11-30T14:00:00+00:00"


def linked(mirror: Mirror, subject: str = REP_A, grant: str = GRANT_A) -> Any:
    rep = mirror.login(subject, ["rep"])
    mirror.link(rep, grant)
    return rep


def move_in_google(mirror: Mirror, event_id: str, grant: str = GRANT_A) -> None:
    mirror.calendar.edit(
        grant, event_id, start=wall("2026-11-30T15:00:00+01:00"),
        end=wall("2026-11-30T16:00:00+01:00"),
    )  # fmt: skip


def starts(mirror: Mirror, visit_id: str) -> str:
    return stored_times(mirror, visit_id)[0].isoformat()


def wire(instant: datetime) -> str:
    return instant.isoformat().replace("+00:00", "Z")


def test_eko503_k06_each_working_link_is_listed_at_least_every_two_minutes(
    mirror: Mirror,
) -> None:
    rep = linked(mirror)
    visit_id, event_id = mirrored(mirror, rep)
    runner = polls(mirror)
    mirror.calendar.forget()
    for step in range(1, 4):
        mirror.clock.advance(minutes=2)
        wait = poll(mirror, runner=runner)
        assert wait is not None and 0 < wait <= 120
        assert len(mirror.calendar.lists()) == step
    # A Google change made at t is on the visit by t + 5 minutes.
    move_in_google(mirror, event_id)
    for _ in range(5):
        mirror.clock.advance(minutes=1)
        poll(mirror, runner=runner)
    assert starts(mirror, visit_id) == MOVED_UTC


def test_eko503_k06_unlinked_lost_and_held_links_are_never_polled(mirror: Mirror) -> None:
    unlinking = linked(mirror, REP_A, GRANT_A)
    mirror.double.revoke_mode = gd.SERVER_ERROR
    assert unlink(unlinking).status_code == 200
    mirror.double.revoke_mode = gd.ACCEPT
    lost = linked(mirror, REP_B, GRANT_B)
    mirror.double.refresh_mode = gd.INVALID_GRANT
    mirror.clock.advance(minutes=2)
    poll(mirror)
    assert link_status(lost)["status"] == "access_lost"
    mirror.double.refresh_mode = gd.ACCEPT
    mirror.double.forget()

    for _ in range(3):
        mirror.clock.advance(minutes=2)
        poll(mirror)

    assert mirror.double.refreshes() == []
    assert mirror.calendar.all() == []


def test_eko503_k06_the_page_open_read_shows_the_new_time_before_the_next_poll(
    mirror: Mirror,
) -> None:
    rep = linked(mirror)
    visit_id, event_id = mirrored(mirror, rep)
    runner = polls(mirror)
    poll(mirror, runner=runner)
    move_in_google(mirror, event_id)
    mirror.clock.advance(seconds=10)
    # Contrast: no request, and the poll that is not yet due reads nothing.
    poll(mirror, runner=runner)
    assert starts(mirror, visit_id) != MOVED_UTC
    before = link_status(rep).get("last_read_at")

    answer = request_read(rep)
    poll(mirror, runner=runner)

    assert answer.status_code == 200, answer.text[:300]
    assert answer.json() == {"started": True, "requested_at": wire(mirror.clock.now())}
    assert starts(mirror, visit_id) == MOVED_UTC
    after = link_status(rep)
    assert after["status"] == "linked"
    assert after["last_read_at"] != before
    assert after["last_read_at"] == mirror.clock.now().isoformat().replace("+00:00", "Z")


def test_eko503_k06_a_poll_already_listing_when_the_page_opens_is_not_the_requested_read(
    mirror: Mirror,
) -> None:
    """A poll lists, Google's change follows, then the page opens while that poll still runs. The
    status read reports that poll at an instant before the answer's `requested_at`; only the read
    carrying the request reports one at or after it, and it shows the new time (R-02 of the fix
    round): the instant the page waits for."""
    rep = linked(mirror)
    visit_id, event_id = mirrored(mirror, rep)
    answers: list[httpx.Response] = []

    def google_change_then_page_open() -> None:
        mirror.clock.advance(seconds=5)
        move_in_google(mirror, event_id)
        answers.append(request_read(rep))

    provider = mirror.app.state.calendar_provider
    poll(mirror, During(provider, "list_events", google_change_then_page_open))

    [answer] = answers
    assert answer.json() == {"started": True, "requested_at": wire(mirror.clock.now())}
    requested_at = datetime.fromisoformat(answer.json()["requested_at"])
    assert starts(mirror, visit_id) != MOVED_UTC
    assert datetime.fromisoformat(link_status(rep)["last_read_at"]) < requested_at
    mirror.clock.advance(seconds=2)
    poll(mirror)
    assert datetime.fromisoformat(link_status(rep)["last_read_at"]) >= requested_at
    assert starts(mirror, visit_id) == MOVED_UTC


def test_eko503_k06_at_most_one_read_per_owner_in_any_30_seconds(mirror: Mirror) -> None:
    rep = linked(mirror)
    second_session = mirror.login(REP_A, ["rep"])
    mirrored(mirror, rep)
    runner = polls(mirror)
    poll(mirror, runner=runner)
    mirror.clock.advance(seconds=10)
    mirror.calendar.forget()

    first = request_read(rep)
    asked = wire(mirror.clock.now())
    poll(mirror, runner=runner)
    mirror.clock.advance(seconds=29.999)
    again = request_read(second_session)
    poll(mirror, runner=runner)

    # The refused request names the standing request's instant, the one its read must reach.
    assert (first.json(), again.json()) == (
        {"started": True, "requested_at": asked}, {"started": False, "requested_at": asked},
    )  # fmt: skip
    assert len(mirror.calendar.lists()) == 1
    # At 30 seconds exactly, a request starts a read again.
    mirror.clock.advance(seconds=0.001)
    assert request_read(second_session).json() == {
        "started": True, "requested_at": wire(mirror.clock.now()),
    }  # fmt: skip
    poll(mirror, runner=runner)
    assert len(mirror.calendar.lists()) == 2


def test_eko503_k06_two_requests_at_the_same_instant_start_one_read(mirror: Mirror) -> None:
    rep = linked(mirror)
    other_tab = mirror.login(REP_A, ["rep"])
    mirrored(mirror, rep)
    runner = polls(mirror)
    poll(mirror, runner=runner)
    mirror.clock.advance(seconds=10)
    mirror.calendar.forget()
    answers: list[httpx.Response] = []
    gate = threading.Barrier(2)

    def send(browser: Any) -> None:
        gate.wait()
        answers.append(request_read(browser))

    threads = [threading.Thread(target=send, args=(b,)) for b in (rep, other_tab)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=30)
    poll(mirror, runner=runner)

    assert sorted(a.json()["started"] for a in answers) == [False, True]
    assert len(mirror.calendar.lists()) == 1


# Only `manager-only` reaches the route's own `rep` check (M28); the application-wide gate refuses
# an administrator-only caller first (`app/auth/gate.py`), which K-06 names as its own observable.
@pytest.mark.parametrize(
    "subject, roles", [(MANAGER, ["manager"]), (ADMINISTRATOR, ["administrator"])],
    ids=["manager-only", "administrator-only"],
)  # fmt: skip
def test_eko503_k06_an_account_without_rep_is_refused_and_nothing_is_stored(
    mirror: Mirror, subject: str, roles: list[str]
) -> None:
    rep = linked(mirror)
    mirrored(mirror, rep)
    runner = polls(mirror)
    poll(mirror, runner=runner)
    mirror.clock.advance(seconds=10)
    caller = mirror.login(subject, roles)
    before = queue_rows(mirror)
    mirror.double.forget()

    refused = request_read(caller)
    poll(mirror, runner=runner)

    assert (refused.status_code, refused.json()) == NOT_PERMITTED
    assert queue_rows(mirror) == before
    assert mirror.calendar.lists() == []
    # Contrast: a rep's session is answered success.
    assert request_read(rep).status_code == 200


@pytest.mark.parametrize("field", ["owner", "subject", "visit_id", "provider", "calendar"])
def test_eko503_k06_the_request_names_nothing(mirror: Mirror, field: str) -> None:
    rep = linked(mirror)
    before = queue_rows(mirror)

    named = request_read(rep, json={field: REP_B})
    in_query = request_read(rep, params={field: REP_B})

    for response in (named, in_query):
        assert response.status_code == 422, response.text[:300]
        assert response.json()["detail"][0]["type"] == "extra_forbidden"
    assert queue_rows(mirror) == before


def test_eko503_k06_rep_bs_request_reads_only_with_bs_grant(mirror: Mirror) -> None:
    rep_a = linked(mirror, REP_A, GRANT_A)
    rep_b = linked(mirror, REP_B, GRANT_B)
    mirrored(mirror, rep_a)
    mirrored(mirror, rep_b)
    runner = polls(mirror)
    poll(mirror, runner=runner)
    mirror.clock.advance(seconds=10)
    mirror.calendar.forget()

    assert request_read(rep_b).json() == {
        "started": True, "requested_at": wire(mirror.clock.now()),
    }  # fmt: skip
    poll(mirror, runner=runner)

    lists = mirror.calendar.lists()
    assert lists and {r.grant for r in lists} == {GRANT_B}


@pytest.mark.parametrize("case", ["never-linked", "access-lost", "held"])
def test_eko503_k06_a_page_open_without_a_working_link_succeeds_and_reads_nothing(
    mirror: Mirror, case: str
) -> None:
    rep = mirror.login(REP_A, ["rep"])
    if case == "access-lost":
        mirror.link(rep, GRANT_A)
        mirror.double.refresh_mode = gd.INVALID_GRANT
        mirror.clock.advance(minutes=2)
        poll(mirror)
        mirror.double.refresh_mode = gd.ACCEPT
    elif case == "held":
        mirror.link(rep, GRANT_A)
        mirrored(mirror, rep)
        answer = mirror.link_answer(rep, GRANT_A)
        assert answer.json() == {"status": "held"}, answer.text[:300]
    mirror.double.forget()

    answer = request_read(rep)
    poll(mirror)

    assert (answer.status_code, answer.json()) == (200, {"started": False})
    assert mirror.double.refreshes() == []
    assert mirror.calendar.all() == []


def test_eko503_k06_edge_a_double_click_starts_one_read(mirror: Mirror) -> None:
    rep = linked(mirror)
    mirrored(mirror, rep)
    runner = polls(mirror)
    poll(mirror, runner=runner)
    mirror.clock.advance(minutes=1)
    mirror.calendar.forget()

    answers = [request_read(rep).json()["started"] for _ in range(2)]
    poll(mirror, runner=runner)
    poll(mirror, runner=runner)

    assert answers == [True, False]
    assert len(mirror.calendar.lists()) == 1


def test_eko503_k06_the_status_read_reports_no_read_before_the_first_one(mirror: Mirror) -> None:
    rep = linked(mirror)
    assert link_status(rep) == {"status": "linked"}
    mirror.clock.advance(minutes=2)
    poll(mirror)
    shown = link_status(rep)
    assert set(shown) == {"status", "last_read_at"}
