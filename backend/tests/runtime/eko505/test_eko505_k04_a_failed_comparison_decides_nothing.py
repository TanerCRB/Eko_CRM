"""EKO-5-05 K-04 (VIS-11, PRH-3; ADR-0006 *Relinking a different Google account* "until the
outcome below is settled, the link is held unused, no event counts as deleted"; C24; the addendum
draft, section 3 *Failure*; C-5 A on #379): a relink whose list fails (a server error, a hang, a
"not found", a failure after the first page) leaves the link held unused, every visit byte-equal,
no prompt and nothing written, and the worker retries the comparison after 30 seconds, then 60,
until the double answers; a direct read that fails after a list that found some leaves that visit
Planned and the link used, and the next poll reads it again; an unconfirmed create is never read
directly or counted as deleted; a grant refused at the comparison is lost access; a relink or an
unlink during the comparison discards its outcome; a comparison whose worker died comes back after
its lease.

Runtime, on real PostgreSQL 18, the OIDC stub and the Google test double with its account model;
every value is synthetic.
"""

from datetime import datetime, timedelta
from typing import Any

import pytest

from tests.runtime.eko301.conftest import REP_A
from tests.runtime.eko501.conftest import OTHER_KEY, link_of, stored_token, unlink
from tests.runtime.eko502.conftest import (
    ENVIRONMENT,
    Mirror,
    event_id_of,
    make_customer,
    plan,
    record,
    sealer,
    visit_and_related_rows,
)
from tests.runtime.eko503.conftest import During, awaiting, poll, state_of
from tests.runtime.eko505.conftest import (
    HELD,
    compare,
    comparison_jobs,
    comparisons,
    first_link,
    link_answer,
    link_state,
    lose,
    strip_environment_key,
)
from tests.support import google_double as gd

pytestmark = pytest.mark.runtime

GRANT = "rt-eko505-k04"
AGAIN = "rt-eko505-k04-again"
FAILURES = ("server-error", "hang", "not-found", "after-first-page")


def lost_with_two(mirror: Mirror) -> tuple[Any, str, str]:
    rep = mirror.login(REP_A, ["rep"])
    first_link(mirror, rep, GRANT)
    customer = make_customer(rep)
    first = plan(rep, customer)
    second = plan(rep, customer, start=("2026-12-01", "10:00"), end=("2026-12-01", "11:00"))
    mirror.run()
    lose(mirror, rep, REP_A, "refused-refresh")
    return rep, first, second


def held(mirror: Mirror, rep: Any, grant: str = AGAIN) -> None:
    answer = link_answer(mirror, rep, grant, GRANT)
    assert (answer.status_code, answer.json()) == (200, HELD), answer.text[:300]


def fail_the_list(mirror: Mirror, failure: str) -> None:
    if failure == "server-error":
        mirror.calendar.script["list"] = [gd.SERVER_ERROR]
    elif failure == "hang":
        mirror.calendar.hang_seconds = 2.0
        mirror.calendar.script["list"] = [gd.HANG]
    elif failure == "not-found":
        mirror.calendar.script["list"] = [gd.NOT_FOUND]
    elif failure == "after-first-page":
        mirror.calendar.page_size = 1
        mirror.calendar.script["list"] = [gd.ACCEPT, gd.SERVER_ERROR]
    else:
        raise AssertionError(failure)


def due_in(mirror: Mirror) -> float:
    jobs = comparison_jobs(mirror)
    # QA (M-EKO-5-05-17): a failed list read as "none found" ends the job instead of retrying it.
    assert len(jobs) == 1, "the comparison is retried, not ended"
    [job] = jobs
    return (datetime.fromisoformat(job["due_at"]) - mirror.clock.now()).total_seconds()


@pytest.mark.parametrize("failure", FAILURES)
def test_eko505_k04_a_failed_relink_list_changes_nothing(mirror: Mirror, failure: str) -> None:
    rep, first, second = lost_with_two(mirror)
    held(mirror, rep)
    before = visit_and_related_rows(mirror.pg)
    mirror.calendar.forget()
    fail_the_list(mirror, failure)

    compare(mirror)

    assert link_state(mirror, REP_A) == "held_unused"
    assert visit_and_related_rows(mirror.pg) == before
    assert mirror.calendar.writes() == []
    assert mirror.calendar.direct_reads() == []
    assert (awaiting(mirror, first), awaiting(mirror, second)) == (False, False)
    assert due_in(mirror) == 30
    # The retry on the *Retry* cadence: not before 30 seconds, then 60 after a second failure.
    mirror.clock.advance(seconds=29)
    lists = len(mirror.calendar.lists())
    compare(mirror)
    assert len(mirror.calendar.lists()) == lists
    mirror.clock.advance(seconds=1)
    mirror.calendar.page_size = 250
    mirror.calendar.script["list"] = [gd.SERVER_ERROR]
    compare(mirror)
    assert link_state(mirror, REP_A) == "held_unused"
    assert due_in(mirror) == 60
    mirror.clock.advance(seconds=60)
    compare(mirror)

    assert link_state(mirror, REP_A) == "linked"
    assert comparison_jobs(mirror) == []
    assert visit_and_related_rows(mirror.pg) == before
    assert (state_of(rep, first), state_of(rep, second)) == ("planned", "planned")


def test_eko505_k04_a_rate_limited_comparison_waits_as_long_as_asked(mirror: Mirror) -> None:
    rep, _, _ = lost_with_two(mirror)
    held(mirror, rep)
    mirror.calendar.script["list"] = [gd.RATE_LIMIT]
    mirror.calendar.retry_after = "600"

    compare(mirror)

    assert link_state(mirror, REP_A) == "held_unused"
    assert due_in(mirror) == 600


def test_eko505_k04_a_failed_direct_read_at_relink_counts_nothing(mirror: Mirror) -> None:
    rep, listed, unlisted = lost_with_two(mirror)
    identifier = event_id_of(mirror.pg, unlisted)
    strip_environment_key(mirror, GRANT, identifier)
    mirror.calendar.cancel(GRANT, identifier)
    held(mirror, rep)
    mirror.calendar.script["get"] = [gd.SERVER_ERROR]
    mirror.calendar.forget()

    compare(mirror)

    assert len(mirror.calendar.direct_reads(identifier)) == 1
    assert state_of(rep, unlisted) == "planned"
    assert awaiting(mirror, unlisted) is False
    assert link_state(mirror, REP_A) == "linked", "a failed direct read leaves the link used"
    # The next poll reads that event again, under the working link, and only then it counts.
    mirror.clock.advance(minutes=2)
    poll(mirror)
    assert len(mirror.calendar.direct_reads(identifier)) == 2
    assert state_of(rep, unlisted) == "awaiting_decision"
    assert state_of(rep, listed) == "planned"


def test_eko505_k04_an_unconfirmed_create_is_never_counted_as_deleted(mirror: Mirror) -> None:
    rep = mirror.login(REP_A, ["rep"])
    first_link(mirror, rep, GRANT)
    customer = make_customer(rep)
    plan(rep, customer)
    mirror.run()
    # A create sent, carried out by Google, its answer lost: the record stays pending.
    mirror.calendar.script["insert"] = [gd.STORE_AND_DROP]
    unanswered = plan(rep, customer, start=("2026-12-01", "10:00"), end=("2026-12-01", "11:00"))
    mirror.run()
    assert (record(mirror.pg, unanswered) or {}).get("state") == "pending"
    identifier = event_id_of(mirror.pg, unanswered)
    lose(mirror, rep, REP_A, "refused-refresh")
    suspended = plan(rep, customer, start=("2026-12-02", "10:00"), end=("2026-12-02", "11:00"))
    suspended_id = event_id_of(mirror.pg, suspended)
    # Google loses the unanswered create's event: absent, it still never counts as a deletion.
    mirror.calendar.remove(GRANT, identifier)
    mirror.calendar.forget()
    held(mirror, rep)

    compare(mirror)

    assert link_state(mirror, REP_A) == "linked"
    for pending in (identifier, suspended_id):
        assert mirror.calendar.direct_reads(pending) == []
    assert (awaiting(mirror, unanswered), awaiting(mirror, suspended)) == (False, False)
    mirror.clock.advance(minutes=1)
    mirror.run()
    for visit_id, event_id in ((unanswered, identifier), (suspended, suspended_id)):
        assert [r.operation for r in mirror.calendar.all() if event_id in r.wire()] == ["insert"]
        assert state_of(rep, visit_id) == "planned"
        assert event_id in mirror.calendar.live(AGAIN)


def test_eko505_k04_a_grant_refused_at_the_comparison_is_lost_access(mirror: Mirror) -> None:
    rep, first, second = lost_with_two(mirror)
    held(mirror, rep)
    before = visit_and_related_rows(mirror.pg)
    mirror.calendar.forget()
    mirror.double.refresh_mode = gd.INVALID_GRANT

    compare(mirror)

    found = link_of(mirror.pg, REP_A)
    assert found is not None and (found["state"], found["token"]) == ("access_lost", None)
    assert comparison_jobs(mirror) == []
    assert visit_and_related_rows(mirror.pg) == before
    assert mirror.calendar.writes() == []


@pytest.mark.parametrize("meanwhile", ["relink", "unlink"])
def test_eko505_k04_a_relink_or_an_unlink_during_the_comparison_discards_its_outcome(
    mirror: Mirror, meanwhile: str
) -> None:
    rep, first, second = lost_with_two(mirror)
    held(mirror, rep)
    before = visit_and_related_rows(mirror.pg)
    mirror.calendar.forget()

    def act() -> None:
        if meanwhile == "relink":
            held(mirror, rep, AGAIN + "-2")
        else:
            assert unlink(rep).status_code == 200

    racing = During(mirror.app.state.calendar_provider, "list_events", act)
    runner = comparisons(mirror, racing)
    assert runner is not None, "the worker's comparison exists"
    runner.run_once(mirror.clock.now())

    if meanwhile == "relink":
        # The earlier outcome is discarded; the relink's own comparison, under its own grant,
        # is the one that uses the link.
        assert [r.grant for r in mirror.calendar.lists()] == [AGAIN, AGAIN + "-2"]
        assert link_state(mirror, REP_A) == "linked"
        assert comparison_jobs(mirror) == []
    else:
        assert link_state(mirror, REP_A) is None
        assert comparison_jobs(mirror) == []
    assert mirror.calendar.writes() == []
    assert visit_and_related_rows(mirror.pg) == before


def test_eko505_k04_a_comparison_whose_worker_died_comes_back_after_its_lease(
    mirror: Mirror,
) -> None:
    rep, _, _ = lost_with_two(mirror)
    held(mirror, rep)
    from app.data.calendar_links import CalendarLinkStore

    assert CalendarLinkStore(mirror.app.state.database).claim_comparison(mirror.clock.now())
    compare(mirror)
    assert link_state(mirror, REP_A) == "held_unused", "leased: not taken twice"
    mirror.clock.advance(seconds=301)
    compare(mirror)
    assert link_state(mirror, REP_A) == "linked"


def test_eko505_k04_the_job_holds_no_token_or_provider_value(mirror: Mirror) -> None:
    rep, _, _ = lost_with_two(mirror)
    held(mirror, rep)
    [job] = comparison_jobs(mirror)
    found = link_of(mirror.pg, REP_A)
    assert found is not None
    assert set(job) == {"id", "kind", "record_id", "attempts", "due_at", "created_at", "position"}
    assert (job["kind"], job["record_id"], job["attempts"], job["position"]) == (
        "compare_link", found["id"], 0, None,
    )  # fmt: skip
    assert datetime.fromisoformat(job["due_at"]) == mirror.clock.now()
    assert timedelta(0) == datetime.fromisoformat(job["created_at"]) - mirror.clock.now()


def test_eko505_k04_a_held_token_the_key_cannot_open_is_retried_and_sends_nothing(
    mirror: Mirror,
) -> None:
    """Assumption A-02 of the EKO-5-05 implementation report: a held link is never made "access
    lost" by a key that cannot open its token, since the worker's restore would then make it
    "linked" with no comparison; it stays held, nothing is sent, and the comparison is retried."""
    rep, first, second = lost_with_two(mirror)
    held(mirror, rep)
    before = visit_and_related_rows(mirror.pg)
    mirror.calendar.forget()
    mirror.double.forget()
    from app.data.calendar_events import CalendarEventStore
    from app.data.calendar_links import CalendarLinkStore
    from app.services.calendar_relink import LinkComparisons

    database = mirror.app.state.database
    LinkComparisons(
        CalendarLinkStore(database),
        CalendarEventStore(database, ENVIRONMENT),
        mirror.app.state.calendar_provider,
        sealer(OTHER_KEY),
        ENVIRONMENT,
    ).run_once(mirror.clock.now())

    assert link_state(mirror, REP_A) == "held_unused"
    assert stored_token(mirror.pg, REP_A) is not None
    assert due_in(mirror) == 30
    assert mirror.calendar.all() == [] and mirror.double.refreshes() == []
    assert visit_and_related_rows(mirror.pg) == before
    mirror.clock.advance(seconds=30)
    compare(mirror)
    assert link_state(mirror, REP_A) == "linked"
