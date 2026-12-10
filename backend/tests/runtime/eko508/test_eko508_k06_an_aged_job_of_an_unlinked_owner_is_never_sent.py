"""EKO-5-08 K-06 (a) (ADR-0006 owner-link rule; ADR-0006-C40 draft): under K-02's inflow, rep C,
never linked, plans a visit at the window's start; at the window's end plus 60 seconds no request
for C's event reached the double, and C's job is still queued and its visit flagged. Contrast: C
links (a first link), and C's suspended job reaches the double within 60 seconds of the link.

Runtime, on real PostgreSQL 18, the OIDC stub and the Google test double, the real worker on the
wall clock; every value is synthetic.
"""

import pytest

from tests.runtime.eko502.conftest import Mirror
from tests.runtime.eko508.overload import BOUND_SECONDS, overload

pytestmark = pytest.mark.runtime

RATE = 1.5


def test_eko508_k06_an_aged_job_of_an_unlinked_owner_is_never_sent(
    mirror: Mirror, monkeypatch: pytest.MonkeyPatch
) -> None:
    run = overload(mirror, monkeypatch, RATE)

    assert run.c_checked_at >= run.window_end + BOUND_SECONDS
    assert run.c_requests_at_check == 0
    assert run.c_jobs_at_check == 1
    assert run.c_flag_at_check is True
    assert all(at >= run.c_checked_at for at, _ in run.requests.get(run.c_event, []))
    sent = run.first(run.c_event, "insert")
    assert sent is not None, "C's job never reached the double after the link"
    assert sent - run.c_linked_at <= BOUND_SECONDS, sent - run.c_linked_at
