"""EKO-5-08 K-01 (R-06; ADR-0006 *Logging*, ADR-0005 *What may appear in logs*): the adoption line
of EKO-5-02's R-01 names the visit job being run, the identifier the job's other lines log, and not
its event record's; the job's other lines are unchanged.

The scenario is EKO-5-02's
`test_eko502_r01_an_answered_update_the_worker_could_not_record_is_adopted`: an update Google
answered but whose outcome the worker could not record, its lease expired, the next pass adopts it.
The contrast is the same update job on another visit, answered and recorded, so the next read
holds the `updated` the application recorded and nothing is adopted. Runtime, on real PostgreSQL
18, the OIDC stub and the Google test double; every value is synthetic.
"""

import logging
from typing import Any

import pytest

from tests.runtime.eko301.conftest import REP_A
from tests.runtime.eko502.conftest import Mirror, edit, jobs_of, make_customer, plan, record

pytestmark = pytest.mark.runtime

GRANT = "rt-eko508-k01"
LOGGER = "app.services.calendar_sync"
ADOPTION = "an earlier update reached the calendar unanswered"


def lines(caplog: pytest.LogCaptureFixture) -> list[str]:
    return [r.getMessage() for r in caplog.records if r.name == LOGGER]


def confirmed_visit(mirror: Mirror, rep: Any, customer: str) -> str:
    visit_id = plan(rep, customer)
    mirror.run()
    assert (record(mirror.pg, visit_id) or {}).get("state") == "confirmed"
    return visit_id


def test_eko508_k01_adoption_line_names_the_job(
    mirror: Mirror, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    from app.data.sessions import StorageUnavailable

    rep = mirror.login(REP_A, ["rep"])
    mirror.link(rep, GRANT)
    customer = make_customer(rep)
    adopted_visit = confirmed_visit(mirror, rep, customer)
    recorded_visit = confirmed_visit(mirror, rep, customer)
    runner = mirror.jobs()
    store = runner._store
    real_written = store.written
    failures = [StorageUnavailable()]

    def written_once_unreachable(*args: Any, **kwargs: Any) -> None:
        if failures:
            raise failures.pop()
        real_written(*args, **kwargs)

    monkeypatch.setattr(store, "written", written_once_unreachable)
    edit(rep, adopted_visit, start=("2026-11-30", "12:00"), end=("2026-11-30", "13:00"))
    [job] = jobs_of(mirror.pg, adopted_visit)
    record_id = (record(mirror.pg, adopted_visit) or {})["id"]
    assert job["id"] != record_id
    runner.run_once(mirror.clock.now())
    assert not failures, "the PATCH was answered and its outcome not recorded"
    mirror.clock.advance(minutes=5, seconds=1)
    caplog.set_level(logging.INFO, logger=LOGGER)
    caplog.clear()

    runner.run_once(mirror.clock.now())

    adopting = lines(caplog)
    assert jobs_of(mirror.pg, adopted_visit) == [], "the adopting pass did not end the job"
    adoption = [line for line in adopting if ADOPTION in line]
    assert len(adoption) == 1, adopting
    assert job["id"] in adoption[0], adoption[0]
    assert record_id not in adoption[0], adoption[0]
    named = [line for line in adopting if line.startswith("visit job ")]
    assert named, adopting
    assert all(line.split()[2].rstrip(":") == job["id"] for line in named), adopting

    # Contrast: the same update job, recorded; the next read holds the application's `updated`.
    edit(rep, recorded_visit, start=("2026-11-30", "12:00"), end=("2026-11-30", "13:00"))
    [contrast_job] = jobs_of(mirror.pg, recorded_visit)
    caplog.clear()

    runner.run_once(mirror.clock.now())

    recorded = lines(caplog)
    assert jobs_of(mirror.pg, recorded_visit) == []
    assert all(ADOPTION not in line for line in recorded), recorded
    others = [line.replace(job["id"], "<job>") for line in adopting if ADOPTION not in line]
    assert others == [line.replace(contrast_job["id"], "<job>") for line in recorded], (
        others,
        recorded,
    )
    assert others, "the adopting pass logged no other line of its job"
