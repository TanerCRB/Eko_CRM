"""EKO-5-05, QA at fix round 1 (C-16 A on #379; A-08 of the fix report): the worker start's queueing
of held links without a job is carried out once per process, and a start-up the database could not
answer is tried again on the next pass rather than counted as done. A link held without a job is
therefore compared even when the database was unavailable at the worker's first pass.

The worker's comparison loop (`LinkComparisons.serve`) runs in a thread on the test's clock, over a
link store whose first start-up queueing finds the database unavailable. Runtime, on real
PostgreSQL 18, the OIDC stub and the Google test double with its account model; every value is
synthetic.
"""

import threading
import time
from datetime import datetime

import pytest

from app.data.calendar_events import CalendarEventStore
from app.data.calendar_links import CalendarLinkStore
from app.data.database import Database
from app.data.sessions import StorageUnavailable
from app.services.calendar_relink import LinkComparisons
from tests.runtime.eko301.conftest import REP_A
from tests.runtime.eko502 import conftest as eko502
from tests.runtime.eko502.conftest import ENVIRONMENT, Mirror, make_customer, plan
from tests.runtime.eko505.conftest import (
    HELD,
    comparison_jobs,
    first_link,
    link_answer,
    link_state,
    lose,
)

pytestmark = pytest.mark.runtime

GRANT = "rt-eko505-qa-c16"
AGAIN = "rt-eko505-qa-c16-again"
# The first pass's failed start-up, the wait, a second pass and a margin.
WITHIN_SECONDS = 12.0


class FirstStartUpUnavailable(CalendarLinkStore):
    """The link store, its first start-up queueing answered as an unavailable database."""

    def __init__(self, database: Database) -> None:
        super().__init__(database)
        self.start_ups = 0

    def queue_unqueued_comparisons(self, now: datetime) -> int:
        self.start_ups += 1
        if self.start_ups == 1:
            raise StorageUnavailable
        return super().queue_unqueued_comparisons(now)


def test_eko505_qa_c16_a_start_up_the_database_did_not_answer_is_tried_again(
    mirror: Mirror,
) -> None:
    rep = mirror.login(REP_A, ["rep"])
    first_link(mirror, rep, GRANT)
    plan(rep, make_customer(rep))
    mirror.run()
    lose(mirror, rep, REP_A, "refused-refresh")
    answer = link_answer(mirror, rep, AGAIN, GRANT)
    assert (answer.status_code, answer.json()) == (200, HELD), answer.text[:300]
    # The held row as revision 0017 left it.
    mirror.pg.rows("DELETE FROM background_job WHERE kind = 'compare_link' RETURNING id")
    assert comparison_jobs(mirror) == []

    database = mirror.app.state.database
    links = FirstStartUpUnavailable(database)
    runner = LinkComparisons(
        links,
        CalendarEventStore(database, ENVIRONMENT),
        mirror.app.state.calendar_provider,
        eko502.sealer(),
        ENVIRONMENT,
    )
    stop = threading.Event()
    loop = threading.Thread(target=runner.serve, args=(stop, mirror.clock, 0.0))
    loop.start()
    try:
        deadline = time.monotonic() + WITHIN_SECONDS
        while time.monotonic() < deadline and link_state(mirror, REP_A) != "linked":
            time.sleep(0.1)
        # One more pass, so a start-up repeated after it was carried out would show.
        time.sleep(2.5)
    finally:
        stop.set()
        loop.join(timeout=30)
    assert not loop.is_alive()

    assert link_state(mirror, REP_A) == "linked", "compared after the start-up was tried again"
    assert links.start_ups == 2, "tried again once, then never after it was carried out"
    assert comparison_jobs(mirror) == []
