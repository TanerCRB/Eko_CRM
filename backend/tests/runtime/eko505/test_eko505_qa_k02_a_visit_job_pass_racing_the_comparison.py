"""EKO-5-05 K-02, QA addition (ADR-0006 *Retry* "While access is lost": "before the run, the worker
reads the owner's calendar once"; the addendum draft, section 3): the worker's visit-job pass runs
on its own thread, concurrently with the relink comparison. A pass that runs while the comparison
is still waiting for the list sends nothing for the relinking owner, so in the double's log no
replayed write under the new grant precedes the list; the same pass after the comparison's outcome
does send the replayed change.

`test_eko505_k02_no_replayed_write_precedes_the_read_of_the_calendar` drives the comparison and the
visit-job pass one after the other, so its log is ordered by the test itself; it stayed green when
the link was used before the list (M-EKO-5-05-03). This test puts a pass inside the list call,
ahead of its answer, where a concurrent worker can be.

Runtime, on real PostgreSQL 18, the OIDC stub and the Google test double with its account model;
every value is synthetic.
"""

from datetime import timedelta

import pytest

from tests.runtime.eko301.conftest import REP_A
from tests.runtime.eko502.conftest import (
    Mirror,
    body_of,
    edit,
    event_id_of,
    jobs_of,
    make_customer,
    plan,
)
from tests.runtime.eko503.conftest import During, stored_times, wall
from tests.runtime.eko505.conftest import HELD, comparisons, first_link, link_answer, lose

pytestmark = pytest.mark.runtime

GRANT = "rt-eko505-qa-k02"
AGAIN = "rt-eko505-qa-k02-again"
WRITES = ("insert", "patch", "delete")
GOOGLE_START = wall("2026-11-30T15:00:00+01:00")
GOOGLE_END = wall("2026-11-30T16:00:00+01:00")
APP_UTC = "2026-11-30T11:00:00+00:00"
GOOGLE_UTC = "2026-11-30T14:00:00+00:00"
OFFSETS = {"google-later": timedelta(seconds=1), "app-later": timedelta(seconds=-1)}


def test_eko505_qa_k02_a_visit_job_pass_while_the_list_is_awaited_sends_nothing(
    mirror: Mirror,
) -> None:
    rep = mirror.login(REP_A, ["rep"])
    first_link(mirror, rep, GRANT)
    visit_id = plan(rep, make_customer(rep))
    mirror.run()
    lose(mirror, rep, REP_A, "refused-refresh")
    edit(rep, visit_id, start=("2026-11-30", "12:00"), end=("2026-11-30", "13:00"))
    answer = link_answer(mirror, rep, AGAIN, GRANT)
    assert (answer.status_code, answer.json()) == (200, HELD)
    mirror.calendar.forget()

    # A visit-job pass of the worker's other thread, run before the list answers.
    def visit_job_pass() -> None:
        mirror.run()

    racing = During(mirror.app.state.calendar_provider, "list_events", visit_job_pass, before=True)
    runner = comparisons(mirror, racing)
    assert runner is not None, "the worker's comparison exists"
    runner.run_once(mirror.clock.now())

    log = [r.operation for r in mirror.calendar.all() if r.grant == AGAIN]
    assert log and log[0] == "list", log
    assert not any(op in WRITES for op in log), "nothing replayed before the outcome"

    # Contrast: the same pass after the outcome sends the change made during the loss.
    mirror.run()
    log = [r.operation for r in mirror.calendar.all() if r.grant == AGAIN]
    first_write = min(i for i, op in enumerate(log) if op in WRITES)
    assert log.index("list") < first_write, log
    assert body_of(mirror, AGAIN, visit_id)["start"]["dateTime"].startswith("2026-11-30T12:00")
    assert jobs_of(mirror.pg, visit_id) == []


@pytest.mark.parametrize("case", sorted(OFFSETS))
def test_eko505_qa_k02_a_google_change_the_comparison_did_not_list_is_read_before_the_replay(
    mirror: Mirror, case: str
) -> None:
    """The comparison's own list applies a Google change it sees (the poll's work), so the
    conflict test in the K-02 file stays green without the replayed update's read-before-write
    (M-EKO-5-05-04 survived there). Here Google's change lands after the list has answered: only
    the replayed update's read before its write can find it."""
    rep = mirror.login(REP_A, ["rep"])
    first_link(mirror, rep, GRANT)
    visit_id = plan(rep, make_customer(rep))
    mirror.run()
    event_id = event_id_of(mirror.pg, visit_id)
    lose(mirror, rep, REP_A, "refused-refresh")
    mirror.clock.advance(minutes=1)
    committed = mirror.clock.now()
    edit(rep, visit_id, start=("2026-11-30", "12:00"), end=("2026-11-30", "13:00"))
    mirror.clock.advance(minutes=1)
    answer = link_answer(mirror, rep, AGAIN, GRANT)
    assert (answer.status_code, answer.json()) == (200, HELD)
    mirror.calendar.forget()

    def google_change() -> None:
        mirror.calendar.edit(
            GRANT, event_id, start=GOOGLE_START, end=GOOGLE_END, at=committed + OFFSETS[case]
        )

    racing = During(mirror.app.state.calendar_provider, "list_events", google_change)
    runner = comparisons(mirror, racing)
    assert runner is not None, "the worker's comparison exists"
    runner.run_once(mirror.clock.now())
    assert stored_times(mirror, visit_id)[0].isoformat() == APP_UTC, "the list did not hold it"
    mirror.run()

    start = mirror.calendar.of(AGAIN)[event_id].body["start"]
    patched = "\n".join(r.raw for r in mirror.calendar.all("patch"))
    assert len(mirror.calendar.direct_reads(event_id)) >= 1, "read before the write"
    if case == "google-later":
        assert stored_times(mirror, visit_id)[0].isoformat() == GOOGLE_UTC
        assert start == GOOGLE_START
        assert "T12:00:00" not in patched, "no write carries the application's older times"
    else:
        # Contrast: Google's change is the earlier one, so the application's is sent.
        assert stored_times(mirror, visit_id)[0].isoformat() == APP_UTC
        assert start["dateTime"].startswith("2026-11-30T12:00")
    assert jobs_of(mirror.pg, visit_id) == []
