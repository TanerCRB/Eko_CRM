"""EKO-5-08 K-05 (ADR-0006 *Background work*, C34; ADR-0006-C40 draft): under K-02's inflow, a
visit's later job is never sent before its earlier job is confirmed, even once it has waited longer
than bound B: visit V's create answered 429 with `Retry-After: 120`, then V edited, so the update
waits behind the create. Contrast: once the create's retry is due and confirmed, V's update reaches
the double within 60 seconds.

The literal "503 with Retry-After" of the criterion is a 429 here: the adapter honours
`Retry-After` only on a rate limit (EKO-5-02 G-1 A), so a 503 would fall due after 30 s, inside the
window. Runtime, on real PostgreSQL 18, the OIDC stub and the Google test double, the real worker
on the wall clock; every value is synthetic.
"""

import pytest

from tests.runtime.eko502.conftest import Mirror
from tests.runtime.eko508.overload import BOUND_SECONDS, SLOW_SECONDS, overload

pytestmark = pytest.mark.runtime

RATE = 1.5


def test_eko508_k05_an_aged_later_job_waits_for_its_visits_earlier_job(
    mirror: Mirror, monkeypatch: pytest.MonkeyPatch
) -> None:
    run = overload(mirror, monkeypatch, RATE)

    requests = run.requests[run.v_event]
    inserts = [at for at, op in requests if op == "insert"]
    update = [at for at, op in requests if op in ("get", "patch")]
    patches = [at for at, op in requests if op == "patch"]
    assert len(inserts) == 2, requests
    assert update and patches, requests
    # The update waited longer than bound B, and nothing of it reached the double before the
    # create's retry was due.
    assert min(update) - run.v_update_committed > BOUND_SECONDS, min(update)
    assert min(update) >= run.v_create_due
    assert max(inserts) < min(patches)
    # Contrast: the create's retry ends no earlier than its answer; the update follows within B.
    assert min(update) - (max(inserts) + SLOW_SECONDS) <= BOUND_SECONDS
