"""EKO-5-05 K-04, fix round 1 (Reviewer R-02 and "Tests I couldn't break on paper" at 561ef26; C-5 A
on #379; ADR-0006 *Retry*; the addendum draft, section 3): time passes during a comparison, so its
instants are read when they happen, never from the start of the worker's pass. A failed list waits
the *Retry* cadence or `Retry-After` from the failure; a grant refused is lost from the refusal; a
comparison claimed later in a pass is leased for `COMPARISON_LEASE` (5 minutes) from its own claim.
A relink or an unlink landing during the direct reads, after the comparison saw the link still
held, discards the outcome "used" or "access lost".

Runtime, on real PostgreSQL 18, the OIDC stub and the Google test double with its account model;
every value is synthetic.
"""

from collections.abc import Callable
from datetime import datetime, timedelta
from typing import Any

import pytest

from app.integrations.calendar import GrantRefused
from tests.runtime.eko301.conftest import REP_A, REP_B
from tests.runtime.eko501.conftest import link_of, unlink
from tests.runtime.eko502.conftest import (
    Mirror,
    event_id_of,
    make_customer,
    plan,
    visit_and_related_rows,
)
from tests.runtime.eko503.conftest import During
from tests.runtime.eko505.conftest import (
    HELD,
    compare,
    comparison_jobs,
    first_link,
    link_answer,
    link_state,
    lose,
    strip_environment_key,
)
from tests.support import google_double as gd

pytestmark = pytest.mark.runtime

GRANT = "rt-eko505-k04-late"
AGAIN = "rt-eko505-k04-late-again"
LATER = AGAIN + "-2"
GRANT_B = "rt-eko505-k04-late-b"
AGAIN_B = "rt-eko505-k04-late-b-again"
ANSWERED_AFTER = timedelta(seconds=15)


def held(mirror: Mirror, rep: Any, grant: str, account: str) -> None:
    answer = link_answer(mirror, rep, grant, account)
    assert (answer.status_code, answer.json()) == (200, HELD), answer.text[:300]


def lost_and_held(mirror: Mirror) -> Any:
    rep = mirror.login(REP_A, ["rep"])
    first_link(mirror, rep, GRANT)
    plan(rep, make_customer(rep))
    mirror.run()
    lose(mirror, rep, REP_A, "refused-refresh")
    held(mirror, rep, AGAIN, GRANT)
    return rep


def slow(mirror: Mirror, operation: str) -> During:
    """The application's provider, answering `operation` `ANSWERED_AFTER` after it was asked."""
    return During(
        mirror.app.state.calendar_provider,
        operation,
        lambda: mirror.clock.advance(seconds=ANSWERED_AFTER.total_seconds()),
        before=True,
    )


def due_at(job: dict[str, Any]) -> datetime:
    return datetime.fromisoformat(job["due_at"])


@pytest.mark.parametrize(
    ("answer", "wait"),
    [(gd.RATE_LIMIT, timedelta(seconds=600)), (gd.SERVER_ERROR, timedelta(seconds=30))],
)
def test_eko505_k04_a_failed_comparison_waits_from_the_failure_not_from_the_pass(
    mirror: Mirror, answer: str, wait: timedelta
) -> None:
    lost_and_held(mirror)
    passed_at = mirror.clock.now()
    mirror.calendar.script["list"] = [answer]
    mirror.calendar.retry_after = "600"

    compare(mirror, slow(mirror, "list_events"))

    assert link_state(mirror, REP_A) == "held_unused"
    [job] = comparison_jobs(mirror)
    answered_at = passed_at + ANSWERED_AFTER
    assert mirror.clock.now() == answered_at
    assert due_at(job) == answered_at + wait, "measured from the answer, as the provider asked"


def test_eko505_k04_a_grant_refused_late_in_a_pass_is_lost_at_the_refusal(mirror: Mirror) -> None:
    lost_and_held(mirror)
    passed_at = mirror.clock.now()
    mirror.double.refresh_mode = gd.INVALID_GRANT

    compare(mirror, slow(mirror, "refresh"))

    found = link_of(mirror.pg, REP_A)
    assert found is not None and found["state"] == "access_lost"
    assert found["lost_at"] == passed_at + ANSWERED_AFTER


class SecondList:
    """The application's provider: the first list is answered `ANSWERED_AFTER` late; at the
    second, the comparison jobs as they stand are kept before it is answered."""

    def __init__(self, mirror: Mirror) -> None:
        self._mirror = mirror
        self._real = mirror.app.state.calendar_provider
        self.calls = 0
        self.jobs_at_second: list[dict[str, Any]] = []

    def __getattr__(self, name: str) -> Any:
        return getattr(self._real, name)

    def list_events(self, *args: Any, **kwargs: Any) -> Any:
        self.calls += 1
        if self.calls == 1:
            self._mirror.clock.advance(seconds=ANSWERED_AFTER.total_seconds())
        elif self.calls == 2:
            self.jobs_at_second = comparison_jobs(self._mirror)
        return self._real.list_events(*args, **kwargs)


def test_eko505_k04_a_comparison_claimed_later_in_a_pass_is_leased_from_its_claim(
    mirror: Mirror,
) -> None:
    rep_a = mirror.login(REP_A, ["rep"])
    first_link(mirror, rep_a, GRANT)
    plan(rep_a, make_customer(rep_a, "Gospodarstwo A 505"))
    rep_b = mirror.login(REP_B, ["rep"])
    first_link(mirror, rep_b, GRANT_B)
    plan(rep_b, make_customer(rep_b, "Gospodarstwo B 505"))
    mirror.run()
    held(mirror, rep_a, AGAIN, GRANT)
    held(mirror, rep_b, AGAIN_B, GRANT_B)
    passed_at = mirror.clock.now()
    provider = SecondList(mirror)

    compare(mirror, provider)

    assert provider.calls == 2
    [second] = provider.jobs_at_second
    assert due_at(second) == passed_at + ANSWERED_AFTER + timedelta(minutes=5), (
        "leased for five minutes from its own claim"
    )
    assert (link_state(mirror, REP_A), link_state(mirror, REP_B)) == ("linked", "linked")


class LateDirectRead:
    """The application's provider: `meanwhile` runs at the first direct read, which is then
    refused as an invalid grant (`refuse`) or answered."""

    def __init__(self, real: Any, meanwhile: Callable[[], None], refuse: bool) -> None:
        self._real = real
        self._meanwhile: Callable[[], None] | None = meanwhile
        self._refuse = refuse

    def __getattr__(self, name: str) -> Any:
        return getattr(self._real, name)

    def read_event(self, *args: Any, **kwargs: Any) -> Any:
        if self._meanwhile is not None:
            action, self._meanwhile = self._meanwhile, None
            action()
            if self._refuse:
                raise GrantRefused
        return self._real.read_event(*args, **kwargs)


@pytest.mark.parametrize("outcome", ["used", "access-lost"])
@pytest.mark.parametrize("meanwhile", ["relink", "unlink"])
def test_eko505_k04_a_relink_or_an_unlink_during_the_direct_reads_discards_the_outcome(
    mirror: Mirror, meanwhile: str, outcome: str
) -> None:
    rep = mirror.login(REP_A, ["rep"])
    first_link(mirror, rep, GRANT)
    customer = make_customer(rep)
    plan(rep, customer)
    unlisted = plan(rep, customer, start=("2026-12-01", "10:00"), end=("2026-12-01", "11:00"))
    mirror.run()
    lose(mirror, rep, REP_A, "refused-refresh")
    # Read directly after the list, so the race lands after the comparison saw the link held.
    strip_environment_key(mirror, GRANT, event_id_of(mirror.pg, unlisted))
    held(mirror, rep, AGAIN, GRANT)
    before = visit_and_related_rows(mirror.pg)
    mirror.calendar.forget()
    # An unlink whose revocation is not confirmed keeps its row, so a write to it is visible.
    mirror.double.revoke_mode = gd.SERVER_ERROR

    def act() -> None:
        if meanwhile == "relink":
            held(mirror, rep, LATER, GRANT)
        else:
            assert unlink(rep).status_code < 300

    provider = LateDirectRead(mirror.app.state.calendar_provider, act, outcome == "access-lost")
    compare(mirror, provider)

    found = link_of(mirror.pg, REP_A)
    assert found is not None
    if meanwhile == "relink":
        # The earlier outcome is discarded; the relink's own comparison, under its own grant,
        # is the one that uses the link.
        assert [r.grant for r in mirror.calendar.lists()] == [AGAIN, LATER]
        assert found["state"] == "linked"
    else:
        assert found["state"] == "unlinked"
        assert found["token"] is not None, "kept for the revocation"
    assert comparison_jobs(mirror) == []
    assert mirror.calendar.writes() == []
    assert visit_and_related_rows(mirror.pg) == before
