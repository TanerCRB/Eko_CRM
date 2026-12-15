"""EKO-5-08 QA contrasts for fix round 1 (reviewer finding R-01; assumptions A-07 and A-08 in the
developer's fix report), on the application's clock:

- A-07, the side the developer leaves untested: at a restore only the jobs that fell due while the
  link was lost become due at the restore; a retry scheduled after the restore keeps its instant,
  and another owner's overdue job is not touched.
- A-08, the other side of the developer's working-link relink: a relink of a link that was lost
  (state `access_lost`, its token kept) is not a relink of a working link, so every suspended job,
  an already-due one included, becomes due at the relink. The same for a relink of a link held
  unused (`held_unused`, its token kept) once the owner no longer has a confirmed event record.

Runtime, on real PostgreSQL 18, the OIDC stub and the Google test double; every value is synthetic.
"""

from datetime import datetime, timedelta
from typing import Any

import pytest

from tests.runtime.eko301.conftest import REP_A, REP_B
from tests.runtime.eko501.conftest import OTHER_KEY, TOKEN_KEY, unlink
from tests.runtime.eko502.conftest import (
    ENVIRONMENT,
    Mirror,
    jobs_of,
    make_customer,
    plan,
    record,
    sealer,
)

pytestmark = pytest.mark.runtime

GRANT_A = "rt-eko508-qa-fix1-a"
GRANT_B = "rt-eko508-qa-fix1-b"
GRANT_B_AGAIN = "rt-eko508-qa-fix1-b-again"
GRANT_B_HELD = "rt-eko508-qa-fix1-b-held"


def link_pass(mirror: Mirror, key: str) -> None:
    """One pass of the worker's link jobs at the test's instant, with the token key `key`; since
    EKO-5-03 (Q-7 A) the link check is the worker's calendar poll, so the pass runs it after the
    link jobs, as `app/worker.py` composes them."""
    from app.data.calendar_events import CalendarEventStore
    from app.data.calendar_links import CalendarLinkStore
    from app.services.calendar_link_jobs import LinkJobs
    from app.services.calendar_poll import CalendarPolls

    database = mirror.app.state.database
    provider = mirror.app.state.calendar_provider
    jobs = LinkJobs(CalendarLinkStore(database), provider, sealer(key))
    jobs.run_once(mirror.clock.now())
    polls = CalendarPolls(
        CalendarLinkStore(database),
        CalendarEventStore(database, ENVIRONMENT),
        provider,
        sealer(key),
        ENVIRONMENT,
    )
    polls.run_once(mirror.clock.now())


def link_state(mirror: Mirror, owner: str) -> str:
    [(state,)] = mirror.pg.rows(
        "SELECT state FROM calendar_link WHERE owner_subject = %s", (owner,)
    )
    found: str = state
    return found


def due_of(job: dict[str, Any]) -> datetime:
    return datetime.fromisoformat(job["due_at"])


def test_eko508_qa_a_restore_keeps_a_later_retry_and_another_owners_job(mirror: Mirror) -> None:
    """B's link is lost through the wrong key; B has one job that falls due while it is lost and
    one retry scheduled 10 minutes after the restore. At the restore the first becomes due at the
    restore; the contrast (one element, a due instant after the restore) keeps its instant. A's
    job, overdue as long but of a link that never stopped working, is not touched."""
    rep_b = mirror.login(REP_B, ["rep"])
    mirror.link(rep_b, GRANT_B)
    mirror.clock.advance(minutes=3)
    link_pass(mirror, OTHER_KEY)
    assert link_state(mirror, REP_B) == "access_lost"
    customer_b = make_customer(rep_b, "Gospodarstwo Przywrócone 508 QA")
    overdue = plan(rep_b, customer_b)
    later = plan(rep_b, customer_b, start=("2026-12-01", "10:00"), end=("2026-12-01", "11:00"))
    rep_a = mirror.login(REP_A, ["rep"])
    mirror.link(rep_a, GRANT_A)
    other_owner = plan(rep_a, make_customer(rep_a))
    [other_before] = jobs_of(mirror.pg, other_owner)
    restore_at = mirror.clock.now() + timedelta(hours=2)
    retry_at = restore_at + timedelta(minutes=10)
    # A retry scheduled after the restore, as a failed attempt with a long wait leaves it.
    mirror.pg.rows(
        "UPDATE background_job SET due_at = %s WHERE id = %s RETURNING id",
        (retry_at, jobs_of(mirror.pg, later)[0]["id"]),
    )
    mirror.clock.at = restore_at

    link_pass(mirror, TOKEN_KEY)

    assert link_state(mirror, REP_B) == "linked"
    assert due_of(jobs_of(mirror.pg, overdue)[0]) == restore_at, "the overdue job not resumed"
    assert due_of(jobs_of(mirror.pg, later)[0]) == retry_at, "the later retry pulled forward"
    assert jobs_of(mirror.pg, other_owner) == [other_before], "another owner's job was moved"


def test_eko508_qa_a_relink_of_a_lost_link_makes_every_job_due_at_the_relink(
    mirror: Mirror,
) -> None:
    """The developer's relink test with one element changed: the previous link is `access_lost`
    (its token kept), not working. B's job, already due 40 s before the relink, becomes due at the
    relink, as at a first link (gate 1, G-B A)."""
    rep_b = mirror.login(REP_B, ["rep"])
    mirror.link(rep_b, GRANT_B)
    mirror.clock.advance(minutes=3)
    link_pass(mirror, OTHER_KEY)
    [(token_kept,)] = mirror.pg.rows(
        "SELECT token IS NOT NULL FROM calendar_link WHERE owner_subject = %s", (REP_B,)
    )
    assert link_state(mirror, REP_B) == "access_lost" and token_kept
    due = plan(rep_b, make_customer(rep_b, "Gospodarstwo Ponownie Połączone 508 QA"))
    committed_at = mirror.clock.now()
    mirror.clock.advance(seconds=40)

    mirror.link(rep_b, GRANT_B_AGAIN)
    relinked_at = mirror.clock.now()

    assert link_state(mirror, REP_B) == "linked"
    assert relinked_at > committed_at
    assert due_of(jobs_of(mirror.pg, due)[0]) == relinked_at, "the lost link's job kept its instant"


def test_eko508_qa_a_relink_of_a_held_link_makes_every_job_due_at_the_relink(
    mirror: Mirror,
) -> None:
    """The same with the previous link `held_unused` (its token kept): B's link was held because B
    had a confirmed event record; that record has since passed to another rep, so the relink is
    `linked`, and B's job, already due 40 s before it, becomes due at the relink."""
    rep_b = mirror.login(REP_B, ["rep"])
    mirror.link(rep_b, GRANT_B)
    customer = make_customer(rep_b, "Gospodarstwo Wstrzymane 508 QA")
    confirmed = plan(rep_b, customer)
    mirror.run()
    assert (record(mirror.pg, confirmed) or {}).get("state") == "confirmed"
    assert unlink(rep_b).status_code == 200
    answer = mirror.link_answer(rep_b, GRANT_B_HELD)
    assert (answer.status_code, answer.json()) == (200, {"status": "held"})
    [(token_kept,)] = mirror.pg.rows(
        "SELECT token IS NOT NULL FROM calendar_link WHERE owner_subject = %s", (REP_B,)
    )
    assert link_state(mirror, REP_B) == "held_unused" and token_kept
    due = plan(rep_b, customer, start=("2026-12-01", "10:00"), end=("2026-12-01", "11:00"))
    committed_at = mirror.clock.now()
    # The confirmed record passes to another rep, as a transfer of the customer leaves it.
    mirror.pg.rows(
        "UPDATE calendar_event SET owner_subject = %s WHERE visit_id = %s RETURNING id",
        (REP_A, confirmed),
    )
    mirror.clock.advance(seconds=40)

    mirror.link(rep_b, GRANT_B_AGAIN)
    relinked_at = mirror.clock.now()

    assert link_state(mirror, REP_B) == "linked"
    assert relinked_at > committed_at
    assert due_of(jobs_of(mirror.pg, due)[0]) == relinked_at, "the held link's job kept its instant"
