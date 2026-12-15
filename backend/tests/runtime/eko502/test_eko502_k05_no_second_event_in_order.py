"""EKO-5-02 K-05 (VIS-7; ADR-0006 *Retry* — *No second event*, *Answers that end a job*, *Removals
not carried out* — and *Background work*; C-1 A, C-2 A, Q-6 A, Q-A7 A; the addendum draft, sections
3, 5, 6 and 7): a retried create never produces a second event, an answer that cannot succeed ends
the job without holding back the visit's later jobs, and the jobs of one visit run one at a time,
in order. Runtime, on real PostgreSQL 18, the OIDC stub and the Google test double; every value is
synthetic.
"""

import logging
import threading
from typing import Any

import pytest

from tests.runtime.eko301.conftest import REP_A
from tests.runtime.eko303.test_eko303_k06_no_nip_in_any_log import every_logger_at_debug
from tests.runtime.eko502.conftest import (
    ENVIRONMENT,
    Mirror,
    body_of,
    cancel,
    edit,
    event_id_of,
    flag,
    jobs_of,
    make_customer,
    plan,
    record,
    stored_flag,
)
from tests.support import google_double as gd

pytestmark = pytest.mark.runtime

GRANT = "rt-k05-rep-a"
ERROR_TEXT = "google-says-mk5x502"
# What every event at the double holds, as Google's always do: a start and an end.
TIMES = {
    "start": {"dateTime": "2026-11-30T10:00:00+01:00", "timeZone": "Europe/Warsaw"},
    "end": {"dateTime": "2026-11-30T11:00:00+01:00", "timeZone": "Europe/Warsaw"},
}


def linked_rep(mirror: Mirror) -> Any:
    rep = mirror.login(REP_A, ["rep"])
    mirror.link(rep, GRANT)
    return rep


def test_eko502_k05_lost_create_response_yields_one_event(mirror: Mirror) -> None:
    rep = linked_rep(mirror)
    mirror.calendar.script["insert"] = [gd.STORE_AND_DROP]
    visit_id = plan(rep, make_customer(rep))
    mirror.run()
    pending = record(mirror.pg, visit_id)
    assert pending is not None and pending["state"] == "pending"
    mirror.clock.advance(seconds=30)
    mirror.run()

    inserts = mirror.calendar.all("insert")
    assert [r.body["id"] for r in inserts] == [pending["event_id"]] * 2
    assert list(mirror.calendar.live(GRANT)) == [pending["event_id"]]
    confirmed = record(mirror.pg, visit_id)
    assert confirmed is not None and confirmed["state"] == "confirmed"
    assert flag(rep, visit_id) is False

    # Contrast: the same content under a fresh identifier is a second event at the double.
    provider = mirror.app.state.calendar_provider
    from app.integrations.calendar import EventContent

    provider.create_event(
        GRANT,
        pending["event_id"][:-4] + "0000",
        EventContent("Wizyta: x", "", None, mirror.clock.now(), mirror.clock.now(), "m"),
    )
    assert len(mirror.calendar.live(GRANT)) == 2


MARKERS: dict[str, dict[str, Any]] = {
    "foreign-marker": {"extendedProperties": {"private": {"eko": "other-env:someone"}}},
    "no-marker": {},
}


@pytest.mark.parametrize("case", sorted(MARKERS))
def test_eko502_k05_exists_with_foreign_or_no_marker_not_taken(mirror: Mirror, case: str) -> None:
    rep = linked_rep(mirror)
    visit_id = plan(rep, make_customer(rep))
    event_id = event_id_of(mirror.pg, visit_id)
    mirror.calendar.plant(GRANT, event_id, {"summary": "Wizyta: ręczna", **TIMES, **MARKERS[case]})
    before = mirror.calendar.snapshot(GRANT)
    mirror.run()
    assert mirror.calendar.snapshot(GRANT) == before
    assert [r.operation for r in mirror.calendar.writes()] == ["insert"]
    assert flag(rep, visit_id) is True
    assert jobs_of(mirror.pg, visit_id) == []
    found = record(mirror.pg, visit_id)
    assert found is not None and found["state"] == "pending"


def test_eko502_k05_exists_but_cancelled_gives_awaiting_decision(mirror: Mirror) -> None:
    """Rewritten by EKO-5-03 (Definition of done line 10; ADR-0006-C34 restated): an "already
    exists" answer for a cancelled event is a deletion in Google, so the Planned visit goes into
    Awaiting decision and its record is "deleted"; nothing is written to the calendar."""
    rep = linked_rep(mirror)
    visit_id = plan(rep, make_customer(rep))
    event_id = event_id_of(mirror.pg, visit_id)
    planted = mirror.calendar.plant(
        GRANT,
        event_id,
        {**TIMES, "extendedProperties": {"private": {"eko": f"{ENVIRONMENT}:{visit_id}"}}},
    )
    planted.status = "cancelled"
    before = mirror.calendar.snapshot(GRANT)
    mirror.run()
    assert mirror.calendar.snapshot(GRANT) == before
    assert [r.operation for r in mirror.calendar.writes()] == ["insert"]
    assert jobs_of(mirror.pg, visit_id) == []
    found = record(mirror.pg, visit_id)
    assert found is not None and found["state"] == "deleted"
    assert read_state(rep, visit_id) == "awaiting_decision"


def read_state(rep: Any, visit_id: str) -> str:
    state: str = rep.send("GET", f"/api/visits/{visit_id}").json()["state"]
    return state


@pytest.mark.parametrize("refusal", [gd.BAD_REQUEST, gd.FORBIDDEN])
def test_eko502_k05_rejected_request_ends_job_later_jobs_run(
    mirror: Mirror, refusal: str, caplog: pytest.LogCaptureFixture
) -> None:
    every_logger_at_debug(caplog)
    rep = linked_rep(mirror)
    mirror.double.error_description = ERROR_TEXT
    visit_id = plan(rep, make_customer(rep))
    mirror.run()
    mirror.calendar.script["patch"] = [refusal]
    edit(rep, visit_id, start=("2026-11-30", "12:00"), end=("2026-11-30", "13:00"))
    mirror.run()
    assert jobs_of(mirror.pg, visit_id) == []
    assert flag(rep, visit_id) is True
    text = "\n".join(r.getMessage() for r in caplog.records)
    assert ERROR_TEXT not in text
    reason = {"bad_request": "invalid", "forbidden": "forbidden"}[refusal]
    assert any(reason in r.getMessage() for r in caplog.records if r.name.startswith("app."))

    edit(rep, visit_id, start=("2026-11-30", "14:00"), end=("2026-11-30", "15:00"))
    mirror.run()
    assert flag(rep, visit_id) is False
    assert body_of(mirror, GRANT, visit_id)["start"]["dateTime"].startswith("2026-11-30T14:00")


@pytest.mark.parametrize("limit", [gd.RATE_LIMIT, gd.RATE_LIMIT_403])
def test_eko502_k05_contrast_a_rate_limit_is_retried_not_ended(mirror: Mirror, limit: str) -> None:
    rep = linked_rep(mirror)
    visit_id = plan(rep, make_customer(rep))
    mirror.run()
    mirror.calendar.script["patch"] = [limit]
    edit(rep, visit_id, start=("2026-11-30", "12:00"), end=("2026-11-30", "13:00"))
    mirror.run()
    [job] = jobs_of(mirror.pg, visit_id)
    assert job["kind"] == "update_event" and job["attempts"] == 1
    mirror.clock.advance(seconds=30)
    mirror.run()
    assert jobs_of(mirror.pg, visit_id) == []
    assert flag(rep, visit_id) is False


def test_eko502_k05_one_visit_jobs_serialised(mirror: Mirror) -> None:
    rep = linked_rep(mirror)
    customer_id = make_customer(rep)
    held = plan(rep, customer_id)
    other = plan(rep, customer_id, start=("2026-12-01", "10:00"), end=("2026-12-01", "11:00"))
    mirror.run()
    held_event, other_event = event_id_of(mirror.pg, held), event_id_of(mirror.pg, other)
    edit(rep, held, start=("2026-11-30", "12:00"), end=("2026-11-30", "13:00"))
    edit(rep, held, start=("2026-11-30", "14:00"), end=("2026-11-30", "15:00"))
    mirror.calendar.hold_ids.add(held_event)
    mirror.calendar.hang_seconds = 20.0
    mirror.calendar.forget()
    first_pass = threading.Thread(target=mirror.run, daemon=True)
    first_pass.start()
    assert mirror.calendar.holding.wait(5)
    edit(rep, other, start=("2026-12-01", "12:00"), end=("2026-12-01", "13:00"))

    mirror.run()

    patched = [r.path.rsplit("/", 1)[-1] for r in mirror.calendar.all("patch")]
    assert patched.count(held_event) == 1, "the visit's next job waited for the held one"
    assert other_event in patched, "another visit's job was sent"
    mirror.calendar.hold_ids.clear()
    mirror.calendar.release.set()
    first_pass.join(30)
    mirror.run()
    assert body_of(mirror, GRANT, held)["start"]["dateTime"].startswith("2026-11-30T14:00")
    assert flag(rep, held) is False


def test_eko502_k05_refused_removal_is_recorded_and_retried_every_24_hours(mirror: Mirror) -> None:
    """Q-A7 A as decided by D-7 on #329 (ADR-0006-C37): a refused deletion is recorded as not
    carried out, retried 24 hours later while the link works, and cleared once the double accepts
    it."""
    rep = linked_rep(mirror)
    visit_id = plan(rep, make_customer(rep))
    mirror.run()
    mirror.calendar.script["delete"] = [gd.FORBIDDEN]
    cancel(rep, visit_id)
    mirror.run()
    found = record(mirror.pg, visit_id)
    assert found is not None and found["state"] == "removal_not_carried_out"
    assert flag(rep, visit_id) is True
    assert len(mirror.calendar.all("delete")) == 1
    [job] = jobs_of(mirror.pg, visit_id)
    assert job["kind"] == "delete_event"

    mirror.clock.advance(hours=23, minutes=59)
    mirror.run()
    assert len(mirror.calendar.all("delete")) == 1
    mirror.clock.advance(minutes=1)
    mirror.run()
    assert len(mirror.calendar.all("delete")) == 2
    assert (record(mirror.pg, visit_id) or {}).get("state") == "deleted"
    assert mirror.calendar.live(GRANT) == {}
    rep = mirror.login(REP_A, ["rep"])  # a session lasts 10 hours
    assert flag(rep, visit_id) is False


def test_eko502_k05_delete_after_an_unanswered_create_reads_again(mirror: Mirror) -> None:
    """The *Answers that end a job* exception (the addendum draft, section 3; ADR-0006-C34): a
    deletion that finds the event absent after a create sent and never answered reads again at
    its next retry step, and deletes an event that has appeared meanwhile."""
    rep = linked_rep(mirror)
    mirror.calendar.script["insert"] = [gd.DROP]
    visit_id = plan(rep, make_customer(rep))
    mirror.run()
    cancel(rep, visit_id)
    mirror.clock.advance(seconds=30)
    mirror.run()
    assert mirror.calendar.all("insert") and len(mirror.calendar.all("insert")) == 1
    assert (record(mirror.pg, visit_id) or {}).get("state") == "pending"
    assert jobs_of(mirror.pg, visit_id) != [], "an absent event is read again, not taken as done"
    event_id = event_id_of(mirror.pg, visit_id)
    # The create lands late.
    mirror.calendar.plant(
        GRANT,
        event_id,
        {**TIMES, "extendedProperties": {"private": {"eko": f"{ENVIRONMENT}:{visit_id}"}}},
    )
    mirror.clock.advance(minutes=5)
    mirror.run()
    assert mirror.calendar.live(GRANT) == {}
    assert (record(mirror.pg, visit_id) or {}).get("state") == "deleted"
    assert stored_flag(mirror.pg, visit_id) is False


def test_eko502_k05_reason_codes_only_are_logged(
    mirror: Mirror, caplog: pytest.LogCaptureFixture
) -> None:
    every_logger_at_debug(caplog)
    rep = linked_rep(mirror)
    mirror.double.error_description = ERROR_TEXT
    mirror.calendar.script["insert"] = [gd.FORBIDDEN]
    plan(rep, make_customer(rep))
    mirror.run()
    assert any(r.levelno >= logging.INFO for r in caplog.records if r.name.startswith("app."))
    assert all(ERROR_TEXT not in r.getMessage() for r in caplog.records)
