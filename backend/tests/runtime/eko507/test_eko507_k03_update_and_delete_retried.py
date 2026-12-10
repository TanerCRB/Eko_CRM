"""EKO-5-07 K-03 (VIS-7; ADR-0006 *Answers that end a job* and *Removals not carried out*, as
narrowed by the EKO-5-07 addendum draft, section 1, ADR-0006-C39): an update (its read before
the write and its write) and a deletion answered `403 accessNotConfigured` are retried on the
*Retry* cadence; a deletion is not recorded as not carried out.

Every scenario starts from a confirmed event: a pending record's update runs the create path,
and a never-sent create's deletion sends nothing. Runtime, on real PostgreSQL 18, the OIDC stub
and the Google test double; every value is synthetic.
"""

from typing import Any

import pytest

from tests.runtime.eko301.conftest import REP_A
from tests.runtime.eko502.conftest import (
    ENVIRONMENT,
    Mirror,
    body_of,
    cancel,
    edit,
    event_id_of,
    jobs_of,
    make_customer,
    plan,
    record,
    stored_flag,
)
from tests.runtime.eko507.conftest import due_after
from tests.support import google_double as gd

pytestmark = pytest.mark.runtime

GRANT = "rt-eko507-k03-rep-a"
CASES = {
    "pre-write-read": ("get", "update_event"),
    "update-write": ("patch", "update_event"),
    "deletion": ("delete", "delete_event"),
}


def linked_rep(mirror: Mirror) -> Any:
    rep = mirror.login(REP_A, ["rep"])
    mirror.link(rep, GRANT)
    return rep


def mirrored(mirror: Mirror) -> tuple[Any, str]:
    rep = linked_rep(mirror)
    visit_id = plan(rep, make_customer(rep))
    mirror.run()
    assert (record(mirror.pg, visit_id) or {}).get("state") == "confirmed"
    return rep, visit_id


@pytest.mark.parametrize("case", sorted(CASES))
def test_eko507_k03_access_not_configured_update_and_delete_are_retried(
    mirror: Mirror, case: str
) -> None:
    operation, kind = CASES[case]
    rep, visit_id = mirrored(mirror)
    mirror.calendar.modes[operation] = gd.ACCESS_NOT_CONFIGURED
    if kind == "delete_event":
        cancel(rep, visit_id)
    else:
        edit(rep, visit_id, start=("2026-11-30", "12:00"), end=("2026-11-30", "13:00"))

    mirror.run()

    [job] = jobs_of(mirror.pg, visit_id)
    assert (job["kind"], job["attempts"]) == (kind, 1)
    assert due_after(mirror, visit_id) == 30, "the Retry cadence, not 24 hours"
    assert (record(mirror.pg, visit_id) or {}).get("state") == "confirmed"

    mirror.calendar.modes[operation] = gd.ACCEPT
    mirror.clock.advance(seconds=30)
    mirror.run()

    if kind == "delete_event":
        assert mirror.calendar.live(GRANT) == {}
        assert (record(mirror.pg, visit_id) or {}).get("state") == "deleted"
    else:
        assert body_of(mirror, GRANT, visit_id)["start"]["dateTime"].startswith("2026-11-30T12:00")
    assert stored_flag(mirror.pg, visit_id) is False
    assert jobs_of(mirror.pg, visit_id) == []


# Contrasts, unchanged: `test_eko502_r03_a_refused_pre_write_read_ends_the_job`,
# `test_eko502_k05_rejected_request_ends_job_later_jobs_run` and
# `test_eko502_k05_refused_removal_is_recorded_and_retried_every_24_hours`.


def test_eko507_k03_read_after_exists_answered_so_is_retried(mirror: Mirror) -> None:
    rep = linked_rep(mirror)
    visit_id = plan(rep, make_customer(rep))
    mirror.calendar.plant(
        GRANT,
        event_id_of(mirror.pg, visit_id),
        {
            "start": {"dateTime": "2026-11-30T10:00:00+01:00", "timeZone": "Europe/Warsaw"},
            "end": {"dateTime": "2026-11-30T11:00:00+01:00", "timeZone": "Europe/Warsaw"},
            "extendedProperties": {"private": {"eko": f"{ENVIRONMENT}:{visit_id}"}},
        },
    )
    mirror.calendar.script["get"] = [gd.ACCESS_NOT_CONFIGURED]
    mirror.run()
    [job] = jobs_of(mirror.pg, visit_id)
    assert (job["kind"], job["attempts"]) == ("create_event", 1)
    assert due_after(mirror, visit_id) == 30

    mirror.clock.advance(seconds=30)
    for _ in range(3):
        mirror.run()
    assert (record(mirror.pg, visit_id) or {}).get("state") == "confirmed"
    assert jobs_of(mirror.pg, visit_id) == []
    assert len(mirror.calendar.live(GRANT)) == 1


def test_eko507_k03_cancelled_while_the_create_retries_ends_with_no_event(mirror: Mirror) -> None:
    rep = linked_rep(mirror)
    mirror.calendar.modes["insert"] = gd.ACCESS_NOT_CONFIGURED
    visit_id = plan(rep, make_customer(rep))
    mirror.run()
    assert (record(mirror.pg, visit_id) or {}).get("create_sent_at") is not None
    assert [j["kind"] for j in jobs_of(mirror.pg, visit_id)] == ["create_event"], "retrying"
    cancel(rep, visit_id)
    mirror.calendar.modes["insert"] = gd.ACCEPT

    for _ in range(4):
        mirror.clock.advance(seconds=900)
        mirror.run()

    assert mirror.calendar.live(GRANT) == {}
    assert (record(mirror.pg, visit_id) or {}).get("state") == "deleted"
    assert stored_flag(mirror.pg, visit_id) is False
    assert jobs_of(mirror.pg, visit_id) == []


def test_eko507_k03_re_read_before_a_deletion_answered_so_is_retried(mirror: Mirror) -> None:
    """The r03 re-read counterpart: a deletion after an unanswered create, whose re-read is
    answered `accessNotConfigured`, is retried, not recorded as not carried out."""
    rep = linked_rep(mirror)
    mirror.calendar.script["insert"] = [gd.DROP]
    visit_id = plan(rep, make_customer(rep))
    mirror.run()
    cancel(rep, visit_id)
    mirror.clock.advance(seconds=30)
    mirror.run()
    assert (record(mirror.pg, visit_id) or {}).get("state") == "pending"
    mirror.calendar.script["get"] = [gd.ACCESS_NOT_CONFIGURED]
    mirror.clock.advance(seconds=30)

    mirror.run()

    assert len(mirror.calendar.all("get")) == 1, "the re-read was sent"
    assert (record(mirror.pg, visit_id) or {}).get("state") == "pending"
    [job] = jobs_of(mirror.pg, visit_id)
    assert (job["kind"], job["attempts"]) == ("delete_event", 2)
    assert due_after(mirror, visit_id) == 60
    assert stored_flag(mirror.pg, visit_id) is True
