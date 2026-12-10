"""EKO-5-07 K-06, QA contrast (ADR-0006 *Background work*; the EKO-5-07 addendum draft, section
1): another owner's visit, alone, is sent while one owner's job is retried on
`403 accessNotConfigured`.

`test_eko507_k06_a_retrying_job_holds_back_no_other_visit_or_owner` asserts the same owner's second
visit first, so a pause of every visit job fails there and its other-owner assertion is never
reached. With no second visit of the same owner, only the other-owner boundary can fail here: a
pause of the retrying owner's jobs alone passes, a process-wide pause fails. Runtime, on real
PostgreSQL 18, the OIDC stub and the Google test double; every value is synthetic.
"""

from datetime import datetime

import pytest

from tests.runtime.eko301.conftest import REP_A, REP_B
from tests.runtime.eko502.conftest import (
    Mirror,
    event_id_of,
    jobs_of,
    make_customer,
    plan,
    stored_flag,
)
from tests.support import google_double as gd

pytestmark = pytest.mark.runtime

GRANT_A = "rt-eko507-k06qa-rep-a"
GRANT_B = "rt-eko507-k06qa-rep-b"


def test_eko507_k06_qa_another_owners_visit_alone_is_not_held_back(mirror: Mirror) -> None:
    rep_a = mirror.login(REP_A, ["rep"])
    mirror.link(rep_a, GRANT_A)
    rep_b = mirror.login(REP_B, ["rep"])
    mirror.link(rep_b, GRANT_B)
    mirror.calendar.script["insert"] = [gd.ACCESS_NOT_CONFIGURED]
    v1 = plan(rep_a, make_customer(rep_a))
    mirror.run()
    [v1_job] = jobs_of(mirror.pg, v1)
    assert v1_job["attempts"] == 1, "the owner A job is retrying"
    v1_due = datetime.fromisoformat(v1_job["due_at"])

    v3 = plan(rep_b, make_customer(rep_b, "Gospodarstwo Testowe 507 QA"))
    mirror.clock.advance(seconds=10)
    mirror.run()

    assert list(mirror.calendar.live(GRANT_B)) == [event_id_of(mirror.pg, v3)]
    assert stored_flag(mirror.pg, v3) is False
    assert jobs_of(mirror.pg, v3) == []
    [still] = jobs_of(mirror.pg, v1)
    assert (still["id"], datetime.fromisoformat(still["due_at"])) == (v1_job["id"], v1_due)
