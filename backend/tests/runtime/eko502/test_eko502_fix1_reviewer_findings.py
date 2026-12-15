"""EKO-5-02 fix round 1 (D-14 on #329): the Reviewer's R-01, R-03, R-04 and R-05 on the worker's
visit jobs (ADR-0006 *Read before write*, *Retry*, *Answers that end a job*; K-01, K-04, K-05).

- R-01: an update Google applied but whose answer was lost, or whose outcome the worker could not
  record, is the application's own write on the next read, not a Google change; a read-back that
  is neither the last synchronised nor the in-flight times still is one, and stops the job.
- R-03: every provider outcome a read or a create can raise ends the job (flag kept), or, for a
  deletion, records the removal as not carried out; none leaves the job.
- R-04: every documented Calendar usage-limit refusal is retried, never ended.
- R-05: a link lost between the claim's two statements gives no job and no exception; the serve
  loop survives any exception.

Runtime, on real PostgreSQL 18, the OIDC stub and the Google test double; every value is synthetic.
"""

import logging
import threading
import time
from datetime import datetime, timedelta
from typing import Any

import pytest
from sqlalchemy import event

from tests.runtime.eko301.conftest import REP_A
from tests.runtime.eko502.conftest import (
    ENVIRONMENT,
    Mirror,
    body_of,
    cancel,
    edit,
    event_id_of,
    flag,
    jobs_of,
    make_customer,
    plan,
    read,
    record,
    stored_flag,
)
from tests.support import google_double as gd

pytestmark = pytest.mark.runtime

GRANT = "rt-fix1-rep-a"


def linked_rep(mirror: Mirror) -> Any:
    rep = mirror.login(REP_A, ["rep"])
    mirror.link(rep, GRANT)
    return rep


def mirrored(mirror: Mirror) -> tuple[Any, str]:
    rep = linked_rep(mirror)
    visit_id = plan(rep, make_customer(rep))
    mirror.run()
    assert (record(mirror.pg, visit_id) or {}).get("state") == "confirmed"
    return rep, visit_id


def starts(mirror: Mirror, visit_id: str) -> str:
    value: str = body_of(mirror, GRANT, visit_id)["start"]["dateTime"]
    return value


# R-01 ---------------------------------------------------------------------------------------------


def test_eko502_r01_a_lost_update_answer_is_the_applications_own_write(mirror: Mirror) -> None:
    rep, visit_id = mirrored(mirror)
    mirror.calendar.script["patch"] = [gd.STORE_AND_DROP]
    edit(rep, visit_id, start=("2026-11-30", "12:00"), end=("2026-11-30", "13:00"))
    mirror.run()
    # Google applied the write; its answer never arrived.
    assert starts(mirror, visit_id).startswith("2026-11-30T12:00")
    assert stored_flag(mirror.pg, visit_id) is True
    mirror.clock.advance(seconds=30)

    mirror.run()

    assert jobs_of(mirror.pg, visit_id) == [], "the retry ended or did not run"
    assert stored_flag(mirror.pg, visit_id) is False
    # Later moves still reach the calendar.
    edit(rep, visit_id, start=("2026-11-30", "14:00"), end=("2026-11-30", "15:00"))
    mirror.run()
    assert starts(mirror, visit_id).startswith("2026-11-30T14:00")
    assert flag(rep, visit_id) is False


def test_eko502_r01_contrast_a_google_change_after_a_lost_answer_is_googles(
    mirror: Mirror,
) -> None:
    """Rewritten by EKO-5-03 (Definition of done line 10; ADR-0006-C34 restated): the change made
    in Google after the lost answer is still taken for Google's, not adopted as the application's
    own write; since the interim is lifted it is applied, being later than the edit."""
    rep, visit_id = mirrored(mirror)
    mirror.calendar.script["patch"] = [gd.STORE_AND_DROP]
    edit(rep, visit_id, start=("2026-11-30", "12:00"), end=("2026-11-30", "13:00"))
    mirror.run()
    mirror.calendar.edit(
        GRANT,
        event_id_of(mirror.pg, visit_id),
        start={"dateTime": "2026-11-30T16:00:00+01:00", "timeZone": "Europe/Warsaw"},
        end={"dateTime": "2026-11-30T17:00:00+01:00", "timeZone": "Europe/Warsaw"},
        at=mirror.clock.now() + timedelta(seconds=1),
    )
    at_google = mirror.calendar.snapshot(GRANT)
    mirror.clock.advance(seconds=30)
    mirror.calendar.forget()

    mirror.run()

    assert [r.operation for r in mirror.calendar.all()] == ["get"]
    assert mirror.calendar.snapshot(GRANT) == at_google
    assert jobs_of(mirror.pg, visit_id) == []
    assert stored_flag(mirror.pg, visit_id) is False
    assert read(rep, visit_id)["starts_at"] == "2026-11-30T15:00:00Z"


def test_eko502_r01_an_answered_update_the_worker_could_not_record_is_adopted(
    mirror: Mirror, monkeypatch: pytest.MonkeyPatch
) -> None:
    from app.data.sessions import StorageUnavailable

    rep, visit_id = mirrored(mirror)
    runner = mirror.jobs()
    store = runner._store
    real_written = store.written
    failures = [StorageUnavailable()]

    def written_once_unreachable(*args: Any, **kwargs: Any) -> None:
        if failures:
            raise failures.pop()
        real_written(*args, **kwargs)

    monkeypatch.setattr(store, "written", written_once_unreachable)
    edit(rep, visit_id, start=("2026-11-30", "12:00"), end=("2026-11-30", "13:00"))
    runner.run_once(mirror.clock.now())
    assert starts(mirror, visit_id).startswith("2026-11-30T12:00")
    assert not failures, "the PATCH was answered and its outcome not recorded"
    # The job's lease brings it back.
    mirror.clock.advance(minutes=5, seconds=1)

    runner.run_once(mirror.clock.now())

    assert jobs_of(mirror.pg, visit_id) == []
    assert stored_flag(mirror.pg, visit_id) is False
    edit(rep, visit_id, start=("2026-11-30", "14:00"), end=("2026-11-30", "15:00"))
    runner.run_once(mirror.clock.now())
    assert starts(mirror, visit_id).startswith("2026-11-30T14:00")


# R-03 ---------------------------------------------------------------------------------------------

READ_REFUSALS = [gd.BAD_REQUEST, gd.FORBIDDEN, gd.CONFLICT]


@pytest.mark.parametrize("refusal", READ_REFUSALS)
def test_eko502_r03_a_refused_pre_write_read_ends_the_job(mirror: Mirror, refusal: str) -> None:
    rep, visit_id = mirrored(mirror)
    mirror.calendar.script["get"] = [refusal]
    edit(rep, visit_id, start=("2026-11-30", "12:00"), end=("2026-11-30", "13:00"))
    mirror.run()
    assert jobs_of(mirror.pg, visit_id) == []
    assert stored_flag(mirror.pg, visit_id) is True
    # The visit's later jobs are not held back.
    edit(rep, visit_id, start=("2026-11-30", "14:00"), end=("2026-11-30", "15:00"))
    mirror.run()
    assert starts(mirror, visit_id).startswith("2026-11-30T14:00")
    assert stored_flag(mirror.pg, visit_id) is False


@pytest.mark.parametrize("refusal", [gd.NOT_FOUND, gd.BAD_REQUEST])
def test_eko502_r03_a_refused_create_ends_the_job(mirror: Mirror, refusal: str) -> None:
    rep = linked_rep(mirror)
    mirror.calendar.script["insert"] = [refusal]
    visit_id = plan(rep, make_customer(rep))
    mirror.run()
    assert jobs_of(mirror.pg, visit_id) == []
    assert stored_flag(mirror.pg, visit_id) is True


@pytest.mark.parametrize("refusal", READ_REFUSALS)
def test_eko502_r03_a_refused_read_after_exists_ends_the_job(mirror: Mirror, refusal: str) -> None:
    rep = linked_rep(mirror)
    visit_id = plan(rep, make_customer(rep))
    mirror.calendar.plant(
        GRANT,
        event_id_of(mirror.pg, visit_id),
        {"extendedProperties": {"private": {"eko": f"{ENVIRONMENT}:{visit_id}"}}},
    )
    mirror.calendar.script["get"] = [refusal]
    mirror.run()
    assert jobs_of(mirror.pg, visit_id) == []
    assert stored_flag(mirror.pg, visit_id) is True


@pytest.mark.parametrize("refusal", [gd.BAD_REQUEST, gd.FORBIDDEN])
def test_eko502_r03_a_refused_re_read_before_a_deletion_records_it_not_carried_out(
    mirror: Mirror, refusal: str
) -> None:
    rep = linked_rep(mirror)
    mirror.calendar.script["insert"] = [gd.DROP]
    visit_id = plan(rep, make_customer(rep))
    mirror.run()
    cancel(rep, visit_id)
    mirror.clock.advance(seconds=30)
    mirror.run()
    assert (record(mirror.pg, visit_id) or {}).get("state") == "pending"
    mirror.calendar.script["get"] = [refusal]
    mirror.clock.advance(seconds=30)

    mirror.run()

    assert (record(mirror.pg, visit_id) or {}).get("state") == "removal_not_carried_out"
    [job] = jobs_of(mirror.pg, visit_id)
    assert job["kind"] == "delete_event"
    assert stored_flag(mirror.pg, visit_id) is True


# R-04 ---------------------------------------------------------------------------------------------


@pytest.mark.parametrize("limit", [gd.DAILY_LIMIT_403, gd.USER_RATE_LIMIT_403, gd.QUOTA_403])
def test_eko502_r04_a_usage_limit_is_retried_not_ended(mirror: Mirror, limit: str) -> None:
    rep = linked_rep(mirror)
    mirror.calendar.script["insert"] = [limit]
    mirror.calendar.retry_after = "120"
    visit_id = plan(rep, make_customer(rep))
    mirror.run()
    mirror.calendar.retry_after = None
    [job] = jobs_of(mirror.pg, visit_id)
    assert (job["kind"], job["attempts"]) == ("create_event", 1)
    mirror.clock.advance(seconds=119)
    mirror.run()
    assert len(mirror.calendar.all("insert")) == 1, "retried before the wait Google asked"
    mirror.clock.advance(seconds=1)
    mirror.run()
    assert jobs_of(mirror.pg, visit_id) == []
    assert stored_flag(mirror.pg, visit_id) is False


def test_eko502_r04_contrast_a_forbidden_create_is_ended(mirror: Mirror) -> None:
    rep = linked_rep(mirror)
    mirror.calendar.script["insert"] = [gd.FORBIDDEN]
    visit_id = plan(rep, make_customer(rep))
    mirror.run()
    assert jobs_of(mirror.pg, visit_id) == []
    assert stored_flag(mirror.pg, visit_id) is True


# R-05 ---------------------------------------------------------------------------------------------

CLAIMS_LINK = "FROM calendar_event JOIN calendar_link"


def test_eko502_r05_a_link_lost_between_the_claims_statements_gives_no_job(
    mirror: Mirror,
) -> None:
    rep = linked_rep(mirror)
    visit_id = plan(rep, make_customer(rep))
    engine = mirror.app.state.database.engine
    lost: list[bool] = []

    def lose_the_link(conn: Any, cursor: Any, statement: str, *rest: Any) -> None:
        if CLAIMS_LINK in statement and not lost:
            lost.append(True)
            mirror.pg.rows(
                "UPDATE calendar_link SET state = 'access_lost', token = NULL, lost_at = now() "
                "RETURNING id"
            )

    event.listen(engine, "before_cursor_execute", lose_the_link)
    try:
        runner = mirror.jobs()
        claimed = runner._store.claim(mirror.clock.now())
    finally:
        event.remove(engine, "before_cursor_execute", lose_the_link)
    assert lost, "the claim's second statement was never reached"
    assert claimed is None
    # The job is not leased away: it waits for the owner's next working link.
    [job] = jobs_of(mirror.pg, visit_id)
    assert datetime.fromisoformat(job["due_at"]) <= mirror.clock.now()


def test_eko502_r05_the_serve_loop_survives_any_exception(
    mirror: Mirror, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.INFO, logger="app.services.calendar_sync")
    rep = linked_rep(mirror)
    runner = mirror.jobs()
    store = runner._store
    real_claim = store.claim
    raised: list[bool] = []

    def claim_failing_once(*args: Any, **kwargs: Any) -> Any:
        if not raised:
            raised.append(True)
            raise RuntimeError("synthetic failure")
        return real_claim(*args, **kwargs)

    monkeypatch.setattr(store, "claim", claim_failing_once)
    monkeypatch.setattr("app.services.calendar_sync.POLL_SECONDS", 0.5)
    visit_id = plan(rep, make_customer(rep))
    stop = threading.Event()
    loop = threading.Thread(target=runner.serve, args=(stop, mirror.clock), daemon=True)
    loop.start()
    try:
        deadline = time.monotonic() + 20
        while time.monotonic() < deadline and not mirror.calendar.live(GRANT):
            time.sleep(0.2)
    finally:
        stop.set()
        loop.join(30)
    assert raised
    assert loop.is_alive() is False
    assert list(mirror.calendar.live(GRANT)) == [event_id_of(mirror.pg, visit_id)]
    failed = [r for r in caplog.records if r.exc_info and r.exc_info[0] is RuntimeError]
    assert failed, "the failure was not logged"
    assert all("synthetic failure" not in r.getMessage() for r in caplog.records)
