"""EKO-5-08 K-02 (Q-01 a; VIS-7; ADR-0006 *Retry*; ADR-0006-C40 draft): under first-attempt inflow
of at least 1.5 times the worker's measured throughput for 60 seconds, a retry that falls due in
the window reaches the double no later than 60 seconds after it became due; a retry due after the
window is not sent before its due instant.

The run is `overload.overload` (the real worker on the wall clock, the application's clock pinned
per step, the double slowed to about 2 jobs per second). "Sent" means the request reached the
double, whatever it answered. Runtime, on real PostgreSQL 18, the OIDC stub and the Google test
double; every value is synthetic. Bounds are measured on the test host.
"""

from collections.abc import Callable

import pytest

from tests.runtime.eko502.conftest import Mirror
from tests.runtime.eko508.overload import BOUND_SECONDS, RETRIES, overload

pytestmark = pytest.mark.runtime

RATE = 1.5
# The sampler sees a request up to 20 ms late; a wall instant read back may be off by a few ms.
EARLY = 0.5


def test_eko508_k02_a_due_retry_is_sent_within_a_minute_under_inflow(
    mirror: Mirror,
    monkeypatch: pytest.MonkeyPatch,
    record_property: Callable[[str, object], None],
) -> None:
    run = overload(mirror, monkeypatch, RATE)
    record_property("mu", run.mu)
    record_property("rate", run.rate)

    assert run.rate >= RATE * run.mu, (run.rate, run.mu)
    assert len(run.retries) == RETRIES
    waits = []
    for event_id, due in run.retries:
        assert run.window_start <= due <= run.window_end, "the retry is not due in the window"
        sent = run.nth(event_id, "insert", 1)
        assert sent is not None, "the retry never reached the double"
        assert sent >= due - EARLY, "the retry was sent before it was due"
        waits.append(sent - due)
    record_property("retry_waits", waits)
    assert max(waits) <= BOUND_SECONDS, waits

    # Contrast: V's create, due after the window (Retry-After 120), is not sent before it is due.
    assert run.v_create_due > run.window_end
    v_retry = run.nth(run.v_event, "insert", 1)
    assert v_retry is not None, "V's create was never retried"
    assert v_retry >= run.v_create_due - EARLY, v_retry - run.v_create_due
