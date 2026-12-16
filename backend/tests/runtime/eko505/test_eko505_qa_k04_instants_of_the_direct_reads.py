"""EKO-5-05 K-04, QA at fix round 1 (Reviewer R-02 at 561ef26; A-07 of the fix report): the
instants a comparison reads after its list are read when they happen. A grant refused at a direct
read is lost at the refusal, not at the start of the comparison; the poll work on the list judges
which visits are still Planned at the instant the list was answered, so a visit that ended while
the list was awaited is not read directly, and its contrast, one that ends after the answer, is.

Runtime, on real PostgreSQL 18, the OIDC stub and the Google test double with its account model;
every value is synthetic.
"""

from datetime import timedelta
from typing import Any

import pytest

from app.integrations.calendar import GrantRefused
from tests.runtime.eko301.conftest import REP_A
from tests.runtime.eko501.conftest import link_of
from tests.runtime.eko502.conftest import Mirror, event_id_of, make_customer, plan
from tests.runtime.eko503.conftest import During, stored_times
from tests.runtime.eko505.conftest import (
    HELD,
    compare,
    first_link,
    link_answer,
    link_state,
    lose,
    strip_environment_key,
)

pytestmark = pytest.mark.runtime

GRANT = "rt-eko505-qa-k04-at"
AGAIN = "rt-eko505-qa-k04-at-again"
ANSWERED_AFTER = timedelta(seconds=15)


class RefusedDirectRead:
    """The application's provider: the first direct read is answered `ANSWERED_AFTER` late, as a
    refused grant."""

    def __init__(self, mirror: Mirror) -> None:
        self._mirror = mirror
        self._real = mirror.app.state.calendar_provider

    def __getattr__(self, name: str) -> Any:
        return getattr(self._real, name)

    def read_event(self, *args: Any, **kwargs: Any) -> Any:
        self._mirror.clock.advance(seconds=ANSWERED_AFTER.total_seconds())
        raise GrantRefused


def held(mirror: Mirror, rep: Any) -> None:
    answer = link_answer(mirror, rep, AGAIN, GRANT)
    assert (answer.status_code, answer.json()) == (200, HELD), answer.text[:300]


def test_eko505_qa_k04_a_grant_refused_at_a_direct_read_is_lost_at_the_refusal(
    mirror: Mirror,
) -> None:
    rep = mirror.login(REP_A, ["rep"])
    first_link(mirror, rep, GRANT)
    customer = make_customer(rep)
    plan(rep, customer)
    unlisted = plan(rep, customer, start=("2026-12-01", "10:00"), end=("2026-12-01", "11:00"))
    mirror.run()
    lose(mirror, rep, REP_A, "refused-refresh")
    strip_environment_key(mirror, GRANT, event_id_of(mirror.pg, unlisted))
    held(mirror, rep)
    began_at = mirror.clock.now()

    compare(mirror, RefusedDirectRead(mirror))

    found = link_of(mirror.pg, REP_A)
    assert found is not None and found["state"] == "access_lost"
    assert found["token"] is None
    assert found["lost_at"] == began_at + ANSWERED_AFTER, "lost when the read was refused"


def slow_list(mirror: Mirror) -> During:
    return During(
        mirror.app.state.calendar_provider,
        "list_events",
        lambda: mirror.clock.advance(seconds=ANSWERED_AFTER.total_seconds()),
        before=True,
    )


@pytest.mark.parametrize(
    ("ends_after_start", "read_directly"),
    [
        # Planned when the comparison began, ended before the list was answered.
        (timedelta(seconds=5), False),
        # Contrast: still Planned when the list was answered.
        (timedelta(seconds=30), True),
    ],
    ids=["ended-while-listed", "ends-after-the-answer"],
)
def test_eko505_qa_k04_the_poll_work_judges_planned_at_the_list_answer(
    mirror: Mirror, ends_after_start: timedelta, read_directly: bool
) -> None:
    rep = mirror.login(REP_A, ["rep"])
    first_link(mirror, rep, GRANT)
    customer = make_customer(rep)
    plan(rep, customer)
    # Local 09:00-10:00 on the clock's day, 08:00-09:00 UTC: the clock starts at 08:00 UTC.
    ending = plan(rep, customer, start=("2026-11-12", "09:00"), end=("2026-11-12", "10:00"))
    mirror.run()
    lose(mirror, rep, REP_A, "refused-refresh")
    ending_event = event_id_of(mirror.pg, ending)
    strip_environment_key(mirror, GRANT, ending_event)
    held(mirror, rep)
    _, ends_at = stored_times(mirror, ending)
    began_at = ends_at - ends_after_start
    assert mirror.clock.now() < began_at
    mirror.clock.advance(seconds=(began_at - mirror.clock.now()).total_seconds())
    mirror.calendar.forget()

    compare(mirror, slow_list(mirror))

    assert link_state(mirror, REP_A) == "linked"
    listed_at = began_at + ANSWERED_AFTER
    assert (began_at < ends_at <= listed_at) is not read_directly
    assert len(mirror.calendar.direct_reads(ending_event)) == (1 if read_directly else 0)
