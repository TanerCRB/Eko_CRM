"""EKO-5-07 K-05 (ADR-0006 *Answers that end a job*, as narrowed by the EKO-5-07 addendum draft,
section 1; C-2 A): nothing else is reclassified. Other 403 reasons, a case-variant, empty or
unknown reason, and a 400 — `accessNotConfigured` included — still end the job with the visit
flagged, and do not hold back the visit's later jobs.

The refused deletion recorded for 24 hours and the retried rate and usage limits are the EKO-5-02
carriers, unchanged. Runtime, on real PostgreSQL 18, the OIDC stub and the Google test double;
every value is synthetic.
"""

import pytest

from tests.runtime.eko301.conftest import REP_A
from tests.runtime.eko502.conftest import (
    Mirror,
    body_of,
    edit,
    jobs_of,
    make_customer,
    plan,
    record,
    stored_flag,
)
from tests.support import google_double as gd

pytestmark = pytest.mark.runtime

GRANT = "rt-eko507-k05-rep-a"
REFUSALS = [
    gd.FORBIDDEN,
    gd.FORBIDDEN_FOR_NON_ORGANIZER,
    gd.INSUFFICIENT_PERMISSIONS,
    gd.ACCESS_NOT_CONFIGURED_CASE,
    gd.NO_REASON_403,
    gd.UNKNOWN_REASON_403,
    gd.ACCESS_NOT_CONFIGURED_400,
    gd.BAD_REQUEST,
]


@pytest.mark.parametrize("refusal", REFUSALS)
def test_eko507_k05_other_refusals_still_end_the_job(mirror: Mirror, refusal: str) -> None:
    rep = mirror.login(REP_A, ["rep"])
    mirror.link(rep, GRANT)
    mirror.calendar.script["insert"] = [refusal]
    visit_id = plan(rep, make_customer(rep))

    mirror.run()

    assert len(mirror.calendar.all("insert")) == 1
    assert jobs_of(mirror.pg, visit_id) == []
    assert stored_flag(mirror.pg, visit_id) is True

    # The visit's later job is not held back.
    edit(rep, visit_id, start=("2026-11-30", "12:00"), end=("2026-11-30", "13:00"))
    mirror.run()
    assert (record(mirror.pg, visit_id) or {}).get("state") == "confirmed"
    assert body_of(mirror, GRANT, visit_id)["start"]["dateTime"].startswith("2026-11-30T12:00")
    assert stored_flag(mirror.pg, visit_id) is False
    assert jobs_of(mirror.pg, visit_id) == []
