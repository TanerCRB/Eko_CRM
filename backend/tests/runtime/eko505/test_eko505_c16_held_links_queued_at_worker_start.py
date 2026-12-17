"""EKO-5-05, fix round 1 (Reviewer R-01 at 561ef26; C-15 read through C-16 A on #379; K-05 as
amended at gate 2): once at each worker start, the worker's comparison loop queues a comparison job
for every link held unused with a token and no job, so a link held before revision 0018, or after a
downgrade and upgrade, is compared. A link left held by "none found" therefore gets one more
marker-filtered list per worker start and nothing else; between worker starts, no further request.
The start-up queueing leaves at most one job per link, also against a relink or an unlink.

A worker start is the worker's own comparison loop (`LinkComparisons.serve`) run in a thread on the
test's clock for a few of its passes, then stopped. Runtime, on real PostgreSQL 18, the OIDC stub
and the Google test double with its account model; every value is synthetic.
"""

import threading
import time
from collections.abc import Callable
from typing import Any

import pytest

from tests.runtime.eko301.conftest import REP_A
from tests.runtime.eko501.conftest import link_of, unlink
from tests.runtime.eko502.conftest import Mirror, make_customer, plan, visit_and_related_rows
from tests.runtime.eko503.conftest import awaiting, state_of
from tests.runtime.eko505.conftest import (
    HELD,
    compare,
    comparison_jobs,
    comparisons,
    first_link,
    link_answer,
    link_state,
    lose,
)
from tests.support import google_double as gd

pytestmark = pytest.mark.runtime

GRANT = "rt-eko505-c16"
AGAIN = "rt-eko505-c16-again"
LATER = AGAIN + "-2"
ELSEWHERE = "rt-eko505-c16-elsewhere"
# Long enough for the loop's start-up and at least two of its passes (one every 2 seconds).
PASSES_SECONDS = 5.0


def worker_start(mirror: Mirror, until: Callable[[], bool] = lambda: False) -> None:
    """The worker's comparison loop from its start, for `PASSES_SECONDS` or until `until` holds
    and one more pass has gone by."""
    runner = comparisons(mirror)
    assert runner is not None, "the worker's comparison exists"
    stop = threading.Event()
    loop = threading.Thread(target=runner.serve, args=(stop, mirror.clock, 0.0))
    loop.start()
    try:
        deadline = time.monotonic() + PASSES_SECONDS
        while time.monotonic() < deadline and not until():
            time.sleep(0.1)
        time.sleep(2.5)
    finally:
        stop.set()
        loop.join(timeout=30)
    assert not loop.is_alive()


def lost(mirror: Mirror) -> tuple[Any, str]:
    rep = mirror.login(REP_A, ["rep"])
    first_link(mirror, rep, GRANT)
    visit_id = plan(rep, make_customer(rep))
    mirror.run()
    lose(mirror, rep, REP_A, "refused-refresh")
    return rep, visit_id


def held(mirror: Mirror, rep: Any, grant: str, account: str) -> None:
    answer = link_answer(mirror, rep, grant, account)
    assert (answer.status_code, answer.json()) == (200, HELD), answer.text[:300]


def without_its_job(mirror: Mirror) -> None:
    """The held row as revision 0017 left it, or as a downgrade to it and back leaves it."""
    mirror.pg.rows("DELETE FROM background_job WHERE kind = 'compare_link' RETURNING id")
    assert comparison_jobs(mirror) == []


def test_eko505_k01_a_link_held_without_a_job_is_compared_after_a_worker_start(
    mirror: Mirror,
) -> None:
    rep, visit_id = lost(mirror)
    held(mirror, rep, AGAIN, GRANT)
    without_its_job(mirror)
    mirror.calendar.forget()
    compare(mirror)
    assert link_state(mirror, REP_A) == "held_unused", "a pass alone queues nothing"
    assert mirror.calendar.all() == []

    worker_start(mirror, until=lambda: link_state(mirror, REP_A) == "linked")

    assert link_state(mirror, REP_A) == "linked"
    assert [r.grant for r in mirror.calendar.lists()] == [AGAIN]
    assert comparison_jobs(mirror) == []
    assert state_of(rep, visit_id) == "planned"


def test_eko505_k05_a_link_held_by_none_found_gets_one_list_per_worker_start(
    mirror: Mirror,
) -> None:
    rep, visit_id = lost(mirror)
    held(mirror, rep, AGAIN, ELSEWHERE)
    compare(mirror)
    assert link_state(mirror, REP_A) == "held_unused"
    assert comparison_jobs(mirror) == []
    before = visit_and_related_rows(mirror.pg)
    mirror.calendar.forget()

    worker_start(mirror)
    assert [r.operation for r in mirror.calendar.all()] == ["list"], "one list at the start"
    for _ in range(3):
        compare(mirror)
    assert [r.operation for r in mirror.calendar.all()] == ["list"], "none between starts"
    worker_start(mirror)

    assert [r.operation for r in mirror.calendar.all()] == ["list", "list"]
    assert mirror.calendar.writes() == [] and mirror.calendar.direct_reads() == []
    assert link_state(mirror, REP_A) == "held_unused"
    assert comparison_jobs(mirror) == []
    assert visit_and_related_rows(mirror.pg) == before
    assert awaiting(mirror, visit_id) is False


def start_up(mirror: Mirror) -> bool:
    """The worker start's queueing alone; whether it was carried out."""
    runner = comparisons(mirror)
    assert runner is not None, "the worker's comparison exists"
    done: bool = runner.start_up(mirror.clock)
    return done


def queue_at_start(mirror: Mirror) -> None:
    assert start_up(mirror) is True


@pytest.mark.parametrize("then", ["relink", "unlink"])
def test_eko505_k04_a_relink_or_an_unlink_after_the_start_up_queueing_leaves_at_most_one_job(
    mirror: Mirror, then: str
) -> None:
    rep, _ = lost(mirror)
    held(mirror, rep, AGAIN, GRANT)
    without_its_job(mirror)
    queue_at_start(mirror)
    queue_at_start(mirror)
    found = link_of(mirror.pg, REP_A)
    assert found is not None
    assert [job["record_id"] for job in comparison_jobs(mirror)] == [found["id"]], "one job"

    if then == "relink":
        held(mirror, rep, LATER, GRANT)
        assert [job["record_id"] for job in comparison_jobs(mirror)] == [found["id"]]
    else:
        mirror.double.revoke_mode = gd.SERVER_ERROR
        assert unlink(rep).status_code < 300
        assert comparison_jobs(mirror) == []
        queue_at_start(mirror)
        assert comparison_jobs(mirror) == [], "an unlinked link is never queued"


def test_eko505_k04_the_start_up_queueing_skips_a_link_a_relink_is_writing(
    mirror: Mirror,
) -> None:
    """A transaction holding the link row as `store` does (locked, its job replaced, not yet
    committed): the start-up queueing neither waits for it nor adds a second job after it."""
    rep, _ = lost(mirror)
    held(mirror, rep, AGAIN, GRANT)
    found = link_of(mirror.pg, REP_A)
    assert found is not None
    without_its_job(mirror)
    with mirror.pg.connect(autocommit=False) as relinking:
        relinking.execute("SELECT id FROM calendar_link WHERE id = %s FOR UPDATE", (found["id"],))
        relinking.execute(
            "INSERT INTO background_job (id, kind, record_id, attempts, due_at, created_at) "
            "VALUES (gen_random_uuid(), 'compare_link', %s, 0, now(), now())",
            (found["id"],),
        )
        done: list[bool] = []
        queueing = threading.Thread(target=lambda: done.append(bool(start_up(mirror))))
        queueing.start()
        queueing.join(timeout=10)
        assert not queueing.is_alive(), "the start-up queueing does not wait for the relink"
        relinking.commit()
    assert done == [True]
    assert [job["record_id"] for job in comparison_jobs(mirror)] == [found["id"]], "one job"
