"""EKO-5-08, reviewer finding R-03: when a liveness deadline of the overload carrier is missed while
the real worker runs, the failure names what is still outstanding (each queued job's identifier,
kind, attempts and due instant) and carries the worker's log lines, so a red run tells a slow host
from a stalled or broken mechanism. Contrast: outside a running worker the message is the
deadline's own text only.

Runtime, on real PostgreSQL 18, the OIDC stub and the Google test double; every value is synthetic.
"""

import pytest

from tests.runtime.eko301.conftest import REP_AND_MANAGER
from tests.runtime.eko502.conftest import Mirror, jobs_of, make_customer, plan
from tests.runtime.eko508.overload import PLANNED, _wait_for, running_worker

pytestmark = pytest.mark.runtime


def test_eko508_r03_a_missed_deadline_names_the_outstanding_jobs_and_the_worker_log(
    mirror: Mirror, monkeypatch: pytest.MonkeyPatch
) -> None:
    rep = mirror.login(REP_AND_MANAGER, ["rep"])
    visit = plan(rep, make_customer(rep, "Gospodarstwo Niewysłane 508"), **PLANNED)
    [job] = jobs_of(mirror.pg, visit)

    with running_worker(mirror, monkeypatch):
        with pytest.raises(AssertionError) as missed:
            _wait_for(lambda: False, 2, "the visit never reached the double")

    message = str(missed.value)
    assert message.startswith("the visit never reached the double")
    assert f"{job['id']} {job['kind']} attempts=0" in message
    assert "worker started" in message

    with pytest.raises(AssertionError) as plain:
        _wait_for(lambda: False, 0.1, "the visit never reached the double")
    assert str(plain.value) == "the visit never reached the double"
