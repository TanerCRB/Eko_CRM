"""EKO-5-08 K-03 (Q-01 b; ADR-0006-C7; C-1; ADR-0006-C40 draft): under the same inflow as K-02,
every first attempt of the burst, the first committed included, reaches the double no later than
60 seconds after its commit returned; at the window's end at least a quarter of the window's
commits are still unsent, so the run is a real overload. Contrast: at 0.75 times the measured
throughput, no more than 4 committed first attempts are unsent at the window's end.

Runtime, on real PostgreSQL 18, the OIDC stub and the Google test double, the real worker on the
wall clock; every value is synthetic. Bounds are measured on the test host.
"""

from collections.abc import Callable

import pytest

from tests.runtime.eko502.conftest import Mirror
from tests.runtime.eko508.overload import BOUND_SECONDS, WINDOW_SECONDS, inflow_only, overload

pytestmark = pytest.mark.runtime

RATE = 1.5
CONTRAST_RATE = 0.75


def test_eko508_k03_every_first_attempt_of_a_burst_within_a_minute(
    mirror: Mirror,
    monkeypatch: pytest.MonkeyPatch,
    record_property: Callable[[str, object], None],
) -> None:
    run = overload(mirror, monkeypatch, RATE)
    record_property("unsent_at_window_end", run.unsent_at(run.window_end))

    assert run.rate >= RATE * run.mu, (run.rate, run.mu)
    assert run.unsent_at(run.window_end) >= 0.25 * run.rate * WINDOW_SECONDS, (
        run.unsent_at(run.window_end),
        run.rate,
    )
    waits = []
    for event_id, committed in run.commits:
        sent = run.first(event_id, "insert")
        assert sent is not None, "a first attempt never reached the double"
        waits.append(sent - committed)
    record_property("first_wait", waits[0])
    record_property("max_wait", max(waits))
    assert waits[0] <= BOUND_SECONDS, ("the first committed", waits[0])
    assert max(waits) <= BOUND_SECONDS, (max(waits), waits.index(max(waits)), len(waits))


def test_eko508_k03_contrast_below_throughput_nothing_piles_up(
    mirror: Mirror,
    monkeypatch: pytest.MonkeyPatch,
    record_property: Callable[[str, object], None],
) -> None:
    mu, rate, unsent = inflow_only(mirror, monkeypatch, CONTRAST_RATE)
    record_property("mu", mu)
    record_property("rate", rate)
    record_property("unsent_at_window_end", unsent)

    assert CONTRAST_RATE * mu <= rate < mu, (rate, mu)
    assert unsent <= 4, unsent
