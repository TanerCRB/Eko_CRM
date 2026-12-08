"""EKO-5-01 K-05 (ADR-0006 *When a stored token is deleted*, *Retry* cadence; VIS-8 "unlinking
deletes no event"; C-4 A; the draft addendum's sections 3 and 4, Q-A3 A, Q-A4 A; ADR-0006-C4,
C32): unlinking revokes the grant, retries a revocation Google does not confirm, deletes the token
only once Google confirms or answers the grant invalid, and deletes no Google event and no
application record.

The retry runs in the worker's calendar step at the test's fixed instants: 30 s after the unlink,
then with the wait doubling up to 15 minutes, then every 15 minutes. Runtime, on real PostgreSQL
18, the OIDC stub, the Google test double and the tests' fake provider; every value is synthetic.
"""

import threading
import urllib.parse
from datetime import timedelta

import httpx
import pytest

from tests.runtime.eko201.conftest import AppFactory, Browser
from tests.runtime.eko301.conftest import REP_A, Crm
from tests.runtime.eko401.conftest import customer, planned_id, visit_body
from tests.runtime.eko404.conftest import body as action_body
from tests.runtime.eko404.conftest import create as create_action
from tests.runtime.eko404.conftest import created_id, own_note
from tests.runtime.eko501.conftest import (
    LINKED,
    NOT_LINKED,
    OTHER_KEY,
    TRY_LATER,
    Links,
    calendar_env,
    complete,
    job_rows,
    link,
    link_of,
    link_rows,
    linked,
    point_at,
    rows_of,
    start,
    started,
    status_of,
    stored_token,
    transaction_rows,
    unlink,
)
from tests.support import google_double as gd
from tests.support.fake_calendar_provider import FakeProvider

pytestmark = pytest.mark.runtime

WITHDRAWN = {"status": "not_linked", "access": "withdrawn"}
PENDING = {"status": "not_linked", "access": "pending"}
REMOVE_BY_HAND = {"status": "not_linked", "access": "remove_by_hand"}
# Seconds after the unlink at which each retry is due: 30, then waits of 60, 120, 240, 480, 900
# (960 capped at 15 minutes) and 900.
RETRIES_DUE = (30, 90, 210, 450, 930, 1830, 2730)


@pytest.mark.parametrize("answer", [gd.ACCEPT, gd.INVALID_GRANT])
def test_eko501_k05_unlink_revokes_then_deletes(links: Links, answer: str) -> None:
    rep = links.login(REP_A, ["rep"])
    linked(links, rep, refresh_token="rt-k05-unlink")
    links.double.revoke_mode = answer

    gone = unlink(rep)

    assert (gone.status_code, gone.json()) == (200, WITHDRAWN), gone.text[:300]
    assert links.double.revoked_tokens() == ["rt-k05-unlink"]
    assert link_rows(links.pg) == []
    assert job_rows(links.pg) == []
    assert status_of(rep) == NOT_LINKED


@pytest.mark.parametrize("failure", [gd.SERVER_ERROR, gd.DROP])
def test_eko501_k05_unconfirmed_revocation_is_retried(links: Links, failure: str) -> None:
    rep = links.login(REP_A, ["rep"])
    linked(links, rep, refresh_token="rt-k05-retry")
    links.double.revoke_mode = failure
    unlinked_at = links.clock.now()

    pending = unlink(rep)

    assert (pending.status_code, pending.json()) == (200, PENDING), pending.text[:300]
    assert status_of(rep) == NOT_LINKED
    kept = link_of(links.pg, REP_A)
    assert kept is not None and kept["state"] == "unlinked" and kept["token"] is not None
    [job] = job_rows(links.pg)
    assert "rt-k05-retry" not in job
    assert kept["id"] in job
    attempts = 1
    for due in RETRIES_DUE:
        links.clock.at = unlinked_at + timedelta(seconds=due - 1)
        links.worker_step()
        assert len(links.double.revocations()) == attempts, due
        links.clock.at = unlinked_at + timedelta(seconds=due)
        links.worker_step()
        attempts += 1
        assert len(links.double.revocations()) == attempts, due
        assert stored_token(links.pg, REP_A) is not None
    assert set(links.double.revoked_tokens()) == {"rt-k05-retry"}
    assert links.double.refreshes() == []
    # Contrast: the next step answered 200 deletes the token and the job.
    links.double.revoke_mode = gd.ACCEPT
    links.clock.at = unlinked_at + timedelta(seconds=RETRIES_DUE[-1] + 900)
    links.worker_step()
    assert link_rows(links.pg) == []
    assert job_rows(links.pg) == []
    assert links.double.refreshes() == []


def test_eko501_k05_rate_limited_revocation_waits_at_least_as_asked(links: Links) -> None:
    rep = links.login(REP_A, ["rep"])
    linked(links, rep)
    links.double.revoke_mode = gd.RATE_LIMIT
    links.double.retry_after = 400
    unlinked_at = links.clock.now()
    assert unlink(rep).json() == PENDING
    # The first wait is the larger of 30 s and the 400 s asked.
    links.clock.at = unlinked_at + timedelta(seconds=399)
    links.worker_step()
    assert len(links.double.revocations()) == 1
    links.clock.at = unlinked_at + timedelta(seconds=400)
    links.worker_step()
    assert len(links.double.revocations()) == 2


def test_eko501_k05_undecryptable_token_at_unlink(links: Links, make_app: AppFactory) -> None:
    rep = links.login(REP_A, ["rep"])
    linked(links, rep, refresh_token="rt-k05-undecryptable")
    # The same database under another key value: the stored token does not open (ADR-0006-C4).
    rekeyed = Crm(
        make_app(**calendar_env(APP_GOOGLE_TOKEN_ENCRYPTION_KEY=OTHER_KEY)),
        links.pg,
        links.crm.stub,
        links.crm.open_browser,
    )
    rekeyed.app.state.clock = links.clock
    point_at(rekeyed.app, links.double)
    again = rekeyed.login(REP_A, ["rep"])
    links.double.forget()

    gone = unlink(again)

    assert (gone.status_code, gone.json()) == (200, REMOVE_BY_HAND), gone.text[:300]
    assert links.double.requests() == []
    assert link_rows(links.pg) == []
    assert job_rows(links.pg) == []
    assert status_of(again) == NOT_LINKED


def test_eko501_k05_unlink_of_a_refused_grant_sends_nothing(links: Links) -> None:
    rep = links.login(REP_A, ["rep"])
    linked(links, rep)
    links.double.refresh_mode = gd.INVALID_GRANT
    links.clock.advance(minutes=2)
    links.worker_step()
    assert stored_token(links.pg, REP_A) is None
    links.double.forget()

    gone = unlink(rep)

    assert (gone.status_code, gone.json()) == (200, WITHDRAWN), gone.text[:300]
    assert links.double.requests() == []
    assert link_rows(links.pg) == []
    assert status_of(rep) == NOT_LINKED


def test_eko501_k05_relink_refused_while_revocation_pending(links: Links) -> None:
    rep = links.login(REP_A, ["rep"])
    linked(links, rep, refresh_token="rt-k05-pending")
    begun = started(start(rep))
    code = links.double.issue(begun.challenge, refresh_token="rt-k05-new")
    links.double.revoke_mode = gd.SERVER_ERROR
    unlinked_at = links.clock.now()
    assert unlink(rep).json() == PENDING
    before = link_rows(links.pg)
    links.double.forget()

    refused_start = start(rep)
    refused_complete = complete(rep, code, begun.state)

    assert (refused_start.status_code, refused_start.json()) == TRY_LATER
    assert (refused_complete.status_code, refused_complete.json()) == TRY_LATER
    assert transaction_rows(links.pg) == []
    assert link_rows(links.pg) == before
    assert links.double.exchanges() == []
    # Contrast: once a retry is confirmed, the same relink stores the new link.
    links.double.revoke_mode = gd.ACCEPT
    links.clock.at = unlinked_at + timedelta(seconds=30)
    links.worker_step()
    assert link_rows(links.pg) == []
    done = link(links, rep, refresh_token="rt-k05-new-2")
    assert (done.status_code, done.json()) == (200, LINKED), done.text[:300]


RECORD_TABLES = ("customer", "customer_contact", "visit", "note", "action", "action_status_change")


def test_eko501_k05_unlink_changes_no_record(links: Links) -> None:
    rep = links.login(REP_A, ["rep"])
    owned = customer(rep, "Gospodarstwo K05 501")
    planned_id(rep, visit_body(owned))
    note = own_note(rep, owned, "Notatka K05 501")
    created_id(create_action(rep, action_body(note, "Akcja K05 501")))
    linked(links, rep)
    before = {table: rows_of(links.pg, table) for table in RECORD_TABLES}

    assert unlink(rep).json() == WITHDRAWN

    assert {table: rows_of(links.pg, table) for table in RECORD_TABLES} == before


def test_eko501_k05_unlink_calls_no_event_operation(links: Links) -> None:
    rep = links.login(REP_A, ["rep"])
    linked(links, rep)
    assert unlink(rep).json() == WITHDRAWN
    assert {r.path for r in links.double.requests()} <= {gd.TOKEN_PATH, gd.REVOKE_PATH}
    # The same unlink against the tests' fake provider: the recorder shows it, and no event call.
    fake = FakeProvider()
    links.app.state.calendar_provider = fake
    url = started(start(rep)).url
    state = dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(url).query))["state"]
    assert complete(rep, fake.issue(), state).json() == LINKED
    assert unlink(rep).json() == WITHDRAWN
    assert "revoke" in fake.calls
    assert fake.event_calls() == []


def test_eko501_k05_edge_unlink_with_no_link_is_idempotent(links: Links) -> None:
    rep = links.login(REP_A, ["rep"])
    for _ in range(2):
        gone = unlink(rep)
        assert (gone.status_code, gone.json()) == (200, WITHDRAWN)
    assert links.double.requests() == []


def test_eko501_k05_edge_two_unlinks_at_once_send_one_revocation(links: Links) -> None:
    one, two = links.login(REP_A, ["rep"]), links.login(REP_A, ["rep"])
    linked(links, one, refresh_token="rt-k05-twice")
    answers: list[httpx.Response] = []
    barrier = threading.Barrier(2)

    def run(browser: Browser) -> None:
        barrier.wait()
        answers.append(unlink(browser))

    threads = [threading.Thread(target=run, args=(b,)) for b in (one, two)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=30)

    assert sorted(a.status_code for a in answers) == [200, 200], [a.text for a in answers]
    assert links.double.revoked_tokens() == ["rt-k05-twice"]
    assert link_rows(links.pg) == []


@pytest.mark.parametrize("failing", ["end_unlink", "postpone_revocation"])
def test_eko501_k05_edge_storage_lost_after_the_unlink_began_reads_not_linked(
    links: Links, monkeypatch: pytest.MonkeyPatch, failing: str
) -> None:
    """R-02 (fix round 1): the database fails after `begin_unlink` committed. The unlink answers
    503, and the owner's next status read is "not linked", so a re-read recovers the screen;
    the token is kept for the worker's revocation job only."""
    from app.data.calendar_links import CalendarLinkStore
    from app.data.sessions import StorageUnavailable

    def unavailable(*_: object, **__: object) -> None:
        raise StorageUnavailable

    rep = links.login(REP_A, ["rep"])
    linked(links, rep, refresh_token="rt-k05-r02")
    if failing == "postpone_revocation":
        links.double.revoke_mode = gd.RATE_LIMIT
        links.double.retry_after = 120
    monkeypatch.setattr(CalendarLinkStore, failing, unavailable)

    failed = unlink(rep)

    assert failed.status_code == 503, failed.text[:300]
    monkeypatch.undo()
    assert status_of(rep) == NOT_LINKED
    kept = link_of(links.pg, REP_A)
    assert kept is not None and kept["state"] == "unlinked" and kept["token"] is not None
    assert len(job_rows(links.pg)) == 1
