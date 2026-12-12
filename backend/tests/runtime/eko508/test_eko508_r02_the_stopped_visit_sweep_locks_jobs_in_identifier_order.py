"""EKO-5-08, reviewer finding R-02: the sweep that ends the jobs of stopped visits
(`end_stopped_jobs`) takes the job rows in identifier order, as a job's end (`_end_job`) and a
resuming link (`resume_owner_jobs`) do, so it never holds a job while waiting for one with a lower
identifier that such a writer holds, and the writers never wait on each other in a cycle.

The writer is stood in for by a transaction holding the job with the median identifier of three
transferred visits' twelve jobs. While the sweep waits for it, exactly the jobs with a lower
identifier are held by the sweep; a sweep that took the rows in its plan's scan order holds
another set (unless that order happens to be identifier order, about 1 run in 900).

Runtime, on real PostgreSQL 18, the OIDC stub; every value is synthetic.
"""

import threading
import time
import uuid

import psycopg
import pytest

from tests.runtime.eko301.conftest import REP_A, REP_B
from tests.runtime.eko502.conftest import Mirror, edit, jobs_of, make_customer, plan

pytestmark = pytest.mark.runtime

VISITS = 3


def _sweep_waits(mirror: Mirror) -> bool:
    [(count,)] = mirror.pg.rows(
        "SELECT count(*) FROM pg_stat_activity WHERE wait_event_type = 'Lock' "
        "AND datname = current_database() AND query LIKE '%%background_job%%' "
        "AND pid <> pg_backend_pid()"
    )
    return bool(count)


def _held(mirror: Mirror, job_id: str) -> bool:
    with mirror.pg.connect() as probe:
        try:
            probe.execute(
                "SELECT id FROM background_job WHERE id = %s FOR UPDATE NOWAIT", (job_id,)
            )
        except psycopg.errors.LockNotAvailable:
            return True
    return False


def test_eko508_r02_the_stopped_visit_sweep_takes_jobs_in_identifier_order(
    mirror: Mirror,
) -> None:
    rep = mirror.login(REP_A, ["rep"])
    customer = make_customer(rep)
    visits = [plan(rep, customer) for _ in range(VISITS)]
    for visit in visits:
        for hour in ("11", "12", "13"):
            edit(rep, visit, start=("2026-11-30", f"{hour}:00"), end=("2026-11-30", f"{hour}:30"))
    ids = sorted(str(uuid.UUID(j["id"])) for v in visits for j in jobs_of(mirror.pg, v))
    assert len(ids) == 4 * VISITS, ids
    median = ids[len(ids) // 2]
    for visit in visits:
        mirror.pg.rows(
            "UPDATE calendar_event SET owner_subject = %s WHERE visit_id = %s RETURNING id",
            (REP_B, visit),
        )
    store = mirror.jobs()._store
    swept: list[int] = []

    holder = mirror.pg.connect(autocommit=False)
    try:
        holder.execute("SELECT id FROM background_job WHERE id = %s FOR UPDATE", (median,))
        sweep = threading.Thread(target=lambda: swept.append(store.end_stopped_jobs()))
        sweep.start()
        deadline = time.monotonic() + 10
        while not _sweep_waits(mirror):
            assert time.monotonic() < deadline, "the sweep never waited for the held job"
            time.sleep(0.05)
        held = [job_id for job_id in ids if job_id != median and _held(mirror, job_id)]
        holder.rollback()
    finally:
        holder.close()
    sweep.join(10)

    assert held == [job_id for job_id in ids if job_id < median]
    assert swept == [4 * VISITS]
    assert all(jobs_of(mirror.pg, v) == [] for v in visits)
