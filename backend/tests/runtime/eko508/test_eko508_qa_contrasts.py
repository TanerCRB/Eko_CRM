"""EKO-5-08 QA contrasts, on the application's clock (ADR-0006-C40 draft; G-B A): the cases the
developer's suite leaves to a single path or to the wall-clock overload run.

- The release write behind a visit's earlier job is tested by the developer through `written`
  only; here through `ended` (a refused create), the other caller of `_end_job`.
- A removal re-queued 24 hours after a refusal is neither pulled forward nor counted as aged from
  its commit; at a later first link it keeps its 24-hour instant while a plain suspended job of the
  same owner becomes due at the link.
- An aged job of an owner with no link is neither taken nor in the way of another owner's job.
- An aged later job of a visit is not taken while the visit's earlier job is not yet due.

Runtime, on real PostgreSQL 18, the OIDC stub and the Google test double; every value is
synthetic.
"""

from datetime import datetime, timedelta
from typing import Any

import pytest

from tests.runtime.eko301.conftest import REP_A, REP_AND_MANAGER
from tests.runtime.eko501.conftest import unlink
from tests.runtime.eko502.conftest import (
    Mirror,
    cancel,
    edit,
    jobs_of,
    make_customer,
    plan,
    record,
)
from tests.support import google_double as gd

pytestmark = pytest.mark.runtime

GRANT = "rt-eko508-qa"
MOVED = {"start": ("2026-11-30", "12:00"), "end": ("2026-11-30", "13:00")}


def due_of(job: dict[str, Any]) -> datetime:
    return datetime.fromisoformat(job["due_at"])


def job_id(mirror: Mirror, visit_id: str) -> str:
    found: str = jobs_of(mirror.pg, visit_id)[0]["id"]
    return found


def claimed_id(mirror: Mirror) -> str | None:
    claimed = mirror.jobs()._store.claim(mirror.clock.now())
    return None if claimed is None else str(claimed.id)


def test_eko508_qa_an_ended_job_releases_its_visits_next_job_at_the_end(mirror: Mirror) -> None:
    """`ended`, not `written`: V's create is refused (403 `forbidden`) on its retry, so it ends
    unconfirmed; V's update, committed 35 s earlier, becomes due at the end, so another visit's
    change committed after the end is still taken first."""
    rep = mirror.login(REP_A, ["rep"])
    mirror.link(rep, GRANT)
    customer = make_customer(rep)
    visit = plan(rep, customer)
    mirror.calendar.script["insert"] = [gd.SERVER_ERROR]
    mirror.run()  # the create's retry is due 30 s later
    mirror.clock.advance(seconds=5)
    edit(rep, visit, **MOVED)
    mirror.clock.advance(seconds=35)
    runner = mirror.jobs()
    create = runner._store.claim(mirror.clock.now())
    assert create is not None and create.kind.name == "CREATE"
    mirror.calendar.script["insert"] = [gd.FORBIDDEN]
    ended_at = mirror.clock.now()
    runner._run(create, ended_at)

    [update] = jobs_of(mirror.pg, visit)
    assert update["kind"] == "update_event"
    assert (record(mirror.pg, visit) or {}).get("state") == "pending", "the create was not ended"
    assert due_of(update) == ended_at, "the update did not become due at the create's end"
    mirror.clock.advance(seconds=0.5)
    other = plan(rep, customer)
    mirror.clock.advance(seconds=0.5)
    assert claimed_id(mirror) == job_id(mirror, other), "the released update was taken as aged"


def test_eko508_qa_a_removal_re_queued_for_24_hours_is_counted_from_its_due_instant(
    mirror: Mirror,
) -> None:
    """A refused deletion is re-queued 24 hours on (D-7): it is not taken a second early, it is
    not aged 10 s after it fell due although committed 24 hours earlier, and 31 s after it fell
    due it is aged and taken ahead of a newer change (the contrast: one element, the time since it
    fell due)."""
    rep = mirror.login(REP_A, ["rep"])
    mirror.link(rep, GRANT)
    customer = make_customer(rep)
    visit = plan(rep, customer)
    mirror.run()
    mirror.calendar.script["delete"] = [gd.FORBIDDEN]
    cancel(rep, visit)
    refused_at = mirror.clock.now()
    mirror.run()
    assert (record(mirror.pg, visit) or {}).get("state") == "removal_not_carried_out"
    [removal] = jobs_of(mirror.pg, visit)
    assert removal["kind"] == "delete_event"
    assert due_of(removal) == refused_at + timedelta(hours=24)

    mirror.clock.advance(hours=23, minutes=59, seconds=59)
    assert claimed_id(mirror) is None, "the removal was taken before its 24 hours"
    assert due_of(jobs_of(mirror.pg, visit)[0]) == refused_at + timedelta(hours=24)

    mirror.clock.at = refused_at + timedelta(hours=24, seconds=5)
    rep = mirror.login(REP_A, ["rep"])  # a session lasts 10 hours
    newer = plan(rep, customer)
    mirror.clock.at = refused_at + timedelta(hours=24, seconds=10)
    assert claimed_id(mirror) == job_id(mirror, newer), "the removal counted as aged from commit"

    mirror.clock.at = refused_at + timedelta(hours=24, seconds=30)
    plan(rep, customer)  # a newer change, committed 1 s before the claim
    mirror.clock.at = refused_at + timedelta(hours=24, seconds=31)
    assert claimed_id(mirror) == removal["id"], "the removal, 31 s due, was not taken as aged"


def test_eko508_qa_a_first_link_does_not_pull_a_removal_forward(mirror: Mirror) -> None:
    """At a first link every suspended job becomes due at the link (G-B A), except a removal not
    carried out, which keeps its 24-hour instant (D-7). Both in one owner's queue: the record whose
    create was never confirmed and whose deletion was recorded not carried out (EKO-5-02 R-03),
    and a visit planned while the owner had no link."""
    rep = mirror.login(REP_A, ["rep"])
    mirror.link(rep, GRANT)
    customer = make_customer(rep)
    mirror.calendar.script["insert"] = [gd.DROP]
    refused = plan(rep, customer)
    mirror.run()
    cancel(rep, refused)
    mirror.clock.advance(seconds=30)
    mirror.run()
    mirror.calendar.script["get"] = [gd.FORBIDDEN]
    mirror.clock.advance(seconds=30)
    mirror.run()
    assert (record(mirror.pg, refused) or {}).get("state") == "removal_not_carried_out"
    [removal] = jobs_of(mirror.pg, refused)
    assert removal["kind"] == "delete_event"
    removal_due = due_of(removal)
    assert removal_due > mirror.clock.now() + timedelta(hours=23)

    assert unlink(rep).status_code == 200
    mirror.clock.advance(seconds=5)
    suspended = plan(rep, customer)
    mirror.clock.advance(minutes=10)
    mirror.link(rep, GRANT)  # no confirmed event record: a first link, jobs resumed
    linked_at = mirror.clock.now()

    assert due_of(jobs_of(mirror.pg, suspended)[0]) == linked_at, "the suspended job not resumed"
    assert due_of(jobs_of(mirror.pg, refused)[0]) == removal_due, "the removal was pulled forward"
    mirror.clock.advance(seconds=1)
    assert claimed_id(mirror) == job_id(mirror, suspended)
    assert claimed_id(mirror) is None, "the removal was taken at the link"


def test_eko508_qa_an_aged_job_of_an_unlinked_owner_is_neither_taken_nor_in_the_way(
    mirror: Mirror,
) -> None:
    """Rep C, never linked, planned a visit 2 hours ago; rep A's change, committed now, is taken,
    and C's job is left as it was. Contrast: once C links (one element), C's job is taken."""
    rep_c = mirror.login(REP_AND_MANAGER, ["rep"])
    unlinked = plan(rep_c, make_customer(rep_c, "Gospodarstwo Niepołączone 508 QA"))
    [before] = jobs_of(mirror.pg, unlinked)
    mirror.clock.advance(hours=2)
    rep_a = mirror.login(REP_A, ["rep"])
    mirror.link(rep_a, GRANT)
    linked = plan(rep_a, make_customer(rep_a))
    mirror.clock.advance(seconds=1)

    assert claimed_id(mirror) == job_id(mirror, linked), "the unlinked owner's job was in the way"
    assert claimed_id(mirror) is None
    assert jobs_of(mirror.pg, unlinked) == [before], "the unlinked owner's job was touched"
    assert mirror.calendar.all() == []

    rep_c = mirror.login(REP_AND_MANAGER, ["rep"])  # a session's idle limit has passed
    mirror.link(rep_c, "rt-eko508-qa-c")
    mirror.clock.advance(seconds=1)
    assert claimed_id(mirror) == before["id"], "the linked owner's job was not taken"


def test_eko508_qa_an_aged_later_job_waits_for_its_visits_earlier_job(mirror: Mirror) -> None:
    """V's create answered 429 with `Retry-After: 120`; V's update, committed 5 s later, is 85 s
    overdue at +90 and still not taken, nor anything leased. Contrast: at +120 (one element: the
    create is due) the create is taken, ahead of the update."""
    rep = mirror.login(REP_A, ["rep"])
    mirror.link(rep, GRANT)
    customer = make_customer(rep)
    start = mirror.clock.now()
    mirror.calendar.retry_after = "120"
    mirror.calendar.script["insert"] = [gd.RATE_LIMIT]
    visit = plan(rep, customer)
    mirror.run()
    mirror.calendar.retry_after = None
    [create] = jobs_of(mirror.pg, visit)
    assert create["attempts"] == 1 and due_of(create) == start + timedelta(seconds=120)
    mirror.clock.advance(seconds=5)
    edit(rep, visit, **MOVED)

    mirror.clock.at = start + timedelta(seconds=90)
    assert claimed_id(mirror) is None, "the aged update overtook its visit's create"
    assert [j["attempts"] for j in jobs_of(mirror.pg, visit)] == [1, 0]
    assert due_of(jobs_of(mirror.pg, visit)[0]) == start + timedelta(seconds=120)

    mirror.clock.at = start + timedelta(seconds=120)
    assert claimed_id(mirror) == create["id"]
