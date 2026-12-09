"""EKO-5-07 K-01 (VIS-7, VIS-8; ADR-0006 *Retry* — *Cadence* — as narrowed by the EKO-5-07
addendum draft, section 1, C-1 A, C-4 A, G-1 A): a create answered `403 accessNotConfigured` is
not ended; its job stays queued and is retried on the ADR-0006 cadence with no bound while the
owner's link works, and the visit's state does not change.

The flag is not the observable (any change unconfirmed for a minute is flagged, ended or not):
the queued job and its due times are. Runtime, on real PostgreSQL 18, the OIDC stub and the
Google test double; every value is synthetic.
"""

from typing import Any

import pytest

from tests.runtime.eko301.conftest import REP_A
from tests.runtime.eko501.conftest import unlink
from tests.runtime.eko502.conftest import Mirror, jobs_of, make_customer, plan, read, record
from tests.runtime.eko507.conftest import WAITS, due_after
from tests.support import google_double as gd

pytestmark = pytest.mark.runtime

GRANT = "rt-eko507-k01-rep-a"
DAY = 24 * 60 * 60


def refused_create(mirror: Mirror) -> tuple[Any, str]:
    rep = mirror.login(REP_A, ["rep"])
    mirror.link(rep, GRANT)
    mirror.calendar.modes["insert"] = gd.ACCESS_NOT_CONFIGURED
    visit_id = plan(rep, make_customer(rep))
    mirror.run()
    return rep, visit_id


def test_eko507_k01_access_not_configured_create_is_retried_on_cadence(mirror: Mirror) -> None:
    rep, visit_id = refused_create(mirror)
    [job] = jobs_of(mirror.pg, visit_id)
    assert (job["kind"], job["attempts"]) == ("create_event", 1)
    found = record(mirror.pg, visit_id)
    assert found is not None and found["state"] == "pending"
    assert found["create_sent_at"] is not None, "the first attempt was sent"
    assert mirror.calendar.live(GRANT) == {}
    assert read(rep, visit_id)["state"] == "planned"

    elapsed = 0
    for wait in WAITS:
        attempts = len(mirror.calendar.all("insert"))
        assert due_after(mirror, visit_id) == wait
        mirror.clock.advance(seconds=wait - 1)
        mirror.run()
        assert len(mirror.calendar.all("insert")) == attempts, "attempted before the cadence"
        mirror.clock.advance(seconds=1)
        mirror.run()
        assert len(mirror.calendar.all("insert")) == attempts + 1
        elapsed += wait
    while elapsed < DAY:
        assert due_after(mirror, visit_id) == 900
        mirror.clock.advance(seconds=900)
        mirror.run()
        elapsed += 900

    [still] = jobs_of(mirror.pg, visit_id)
    assert still["id"] == job["id"]
    assert still["attempts"] == len(mirror.calendar.all("insert"))
    assert due_after(mirror, visit_id) == 900, "no bound after 24 hours of failures (C-4 A)"
    assert (record(mirror.pg, visit_id) or {}).get("state") == "pending"
    rep = mirror.login(REP_A, ["rep"])  # a session lasts 10 hours
    assert read(rep, visit_id)["state"] == "planned"
    assert mirror.calendar.live(GRANT) == {}


# Contrast: `test_eko502_r04_contrast_a_forbidden_create_is_ended`, unchanged.


def test_eko507_k01_retry_after_on_this_answer_is_not_honoured(mirror: Mirror) -> None:
    """G-1 A: the ADR-0006 cadence alone applies; a `Retry-After: 600` still gives 30 s."""
    mirror.calendar.retry_after = "600"
    _, visit_id = refused_create(mirror)
    mirror.calendar.retry_after = None
    assert due_after(mirror, visit_id) == 30


def grant_traffic(mirror: Mirror) -> list[str]:
    calendar = [f"{r.method} {r.path}" for r in mirror.calendar.all() if r.grant == GRANT]
    refreshes = [r.path for r in mirror.double.refreshes() if r.form.get("refresh_token") == GRANT]
    return calendar + refreshes


def test_eko507_k01_unlinked_while_retrying_suspends_and_relink_resumes(mirror: Mirror) -> None:
    rep, visit_id = refused_create(mirror)
    [job] = jobs_of(mirror.pg, visit_id)
    assert unlink(rep).status_code == 200
    mirror.calendar.forget()
    mirror.double.forget()

    for _ in range(4):
        mirror.clock.advance(seconds=900)
        mirror.run()

    assert grant_traffic(mirror) == [], "no request reaches Google for an owner with no link"
    [suspended] = jobs_of(mirror.pg, visit_id)
    assert suspended["id"] == job["id"]

    mirror.calendar.modes["insert"] = gd.ACCEPT
    rep = mirror.login(REP_A, ["rep"])  # the session's idle limit has passed
    mirror.link(rep, GRANT)
    mirror.clock.advance(seconds=900)
    mirror.run()
    inserts = mirror.calendar.all("insert")
    assert [r.body["id"] for r in inserts] == [(record(mirror.pg, visit_id) or {})["event_id"]]
    assert jobs_of(mirror.pg, visit_id) == []
    assert (record(mirror.pg, visit_id) or {}).get("state") == "confirmed"
