"""EKO-5-02 K-04 (VIS-7; ADR-0006 *Background work*, *Retry of Unsynchronised visits*; C-3 A, G-2 A,
Q-5 A; the addendum draft, sections 2, 4 and 5): without a working link, or with Google failing, a
visit change is saved and answered without waiting, flagged Unsynchronised, retried on the
ADR-0006 cadence, synchronised with the latest data, and the flag clears only on confirmation of
the latest change.

Under Q-A3 A the write's own answer shows the flag as stored before the worker's pass; the flag is
read after the pass. The worker's visit-job pass runs at the test's instant. Runtime, on real
PostgreSQL 18, the OIDC stub and the Google test double; every value is synthetic.
"""

import threading
import time
from datetime import timedelta
from typing import Any

import pytest

from tests.runtime.eko301.conftest import MANAGER, REP_A
from tests.runtime.eko401.conftest import visit_body
from tests.runtime.eko501.conftest import link_of, status_of, unlink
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
    sealer,
    stored_flag,
)
from tests.support import google_double as gd

pytestmark = pytest.mark.runtime

GRANT = "rt-k04-rep-a"
VISIT_KEYS = {"id", "customer", "starts_at", "ends_at", "own_address", "state", "moved"}


def lose_access(mirror: Mirror, rep: Any) -> None:
    """Access lost at the worker's link check, which since EKO-5-03 (Q-7 A) is its calendar
    poll."""
    from app.data.calendar_events import CalendarEventStore
    from app.data.calendar_links import CalendarLinkStore
    from app.services.calendar_poll import CalendarPolls

    mirror.link(rep, GRANT)
    mirror.double.refresh_mode = gd.INVALID_GRANT
    mirror.clock.advance(minutes=2)
    database = mirror.app.state.database
    CalendarPolls(
        CalendarLinkStore(database),
        CalendarEventStore(database, ENVIRONMENT),
        mirror.app.state.calendar_provider,
        sealer(),
        ENVIRONMENT,
    ).run_once(mirror.clock.now())
    mirror.double.refresh_mode = gd.ACCEPT
    found = link_of(mirror.pg, REP_A)
    assert found is not None and found["state"] == "access_lost"


def unlinked(mirror: Mirror, rep: Any, revoke: str) -> None:
    mirror.link(rep, GRANT)
    mirror.double.revoke_mode = revoke
    assert unlink(rep).status_code == 200


OWNER_STATES = {
    "never-linked": lambda m, rep: None,
    "unlinked": lambda m, rep: unlinked(m, rep, gd.ACCEPT),
    "revocation-pending": lambda m, rep: unlinked(m, rep, gd.SERVER_ERROR),
    "access-lost": lose_access,
}


@pytest.mark.parametrize("owner_state", sorted(OWNER_STATES))
def test_eko502_k04_unlinked_owner_change_saved_flagged_nothing_sent(
    mirror: Mirror, owner_state: str
) -> None:
    rep = mirror.login(REP_A, ["rep"])
    manager = mirror.login(MANAGER, ["manager"])
    OWNER_STATES[owner_state](mirror, rep)
    customer_id = make_customer(rep)
    mirror.calendar.forget()
    mirror.double.forget()

    answer = rep.send("POST", "/api/visits", json=visit_body(customer_id))
    assert answer.status_code == 201
    created = answer.json()
    assert set(created) == VISIT_KEYS | {"unsynchronised"}
    assert created["unsynchronised"] is False  # as stored before the worker's pass (Q-A3 A)
    moved = plan(rep, customer_id, start=("2026-12-01", "10:00"), end=("2026-12-01", "11:00"))
    edit(rep, moved, start=("2026-12-01", "12:00"), end=("2026-12-01", "13:00"))
    cancelled = plan(rep, customer_id, start=("2026-12-02", "10:00"), end=("2026-12-02", "11:00"))
    cancel(rep, cancelled)

    mirror.run()

    for visit_id in (created["id"], moved, cancelled):
        assert flag(rep, visit_id) is True, visit_id
        assert flag(manager, visit_id) is True, visit_id  # Q-5 A: every reader sees it
        assert jobs_of(mirror.pg, visit_id) != [], "suspended, never discarded"
    listed = rep.send("GET", "/api/visits").json()["items"]
    assert {v["id"]: v["unsynchronised"] for v in listed} == {
        created["id"]: True, moved: True, cancelled: True,
    }  # fmt: skip
    assert mirror.calendar.all() == []
    assert mirror.double.refreshes() == []


def test_eko502_k04_contrast_a_linked_owner_is_not_flagged(mirror: Mirror) -> None:
    rep = mirror.login(REP_A, ["rep"])
    mirror.link(rep, GRANT)
    visit_id = plan(rep, make_customer(rep))
    mirror.run()
    assert flag(rep, visit_id) is False
    assert mirror.calendar.live(GRANT) != {}


def test_eko502_k04_write_answers_while_google_hangs(mirror: Mirror) -> None:
    rep = mirror.login(REP_A, ["rep"])
    mirror.link(rep, GRANT)
    customer_id = make_customer(rep)
    mirror.calendar.modes = dict.fromkeys(gd.OPERATIONS, gd.HANG)
    mirror.calendar.hang_seconds = 6.0
    visit_id = plan(rep, customer_id)
    worker = threading.Thread(target=mirror.run, daemon=True)
    worker.start()
    assert mirror.calendar.holding.wait(5), "the worker's create reached the double"
    refreshes_before = len(mirror.double.refreshes())
    requests_before = len(mirror.calendar.all())

    timings = []
    for change in (
        lambda: plan(rep, customer_id, start=("2026-12-03", "10:00"), end=("2026-12-03", "11:00")),
        lambda: edit(rep, visit_id, start=("2026-11-30", "12:00"), end=("2026-11-30", "13:00")),
        lambda: cancel(rep, visit_id),
    ):
        started = time.monotonic()
        change()
        timings.append(time.monotonic() - started)

    assert max(timings) < 2.0, timings
    # Nothing but the worker's one held request reached Google while the API answered.
    assert len(mirror.calendar.all()) == requests_before
    assert len(mirror.double.refreshes()) == refreshes_before
    mirror.calendar.release.set()
    worker.join(30)


def due_after(mirror: Mirror, visit_id: str) -> float:
    [job] = jobs_of(mirror.pg, visit_id)
    from datetime import datetime

    due = datetime.fromisoformat(job["due_at"])
    return (due - mirror.clock.now()).total_seconds()


WAITS = [30, 60, 120, 240, 480, 900, 900]


@pytest.mark.parametrize("mode", [gd.SERVER_ERROR, gd.DROP, gd.HANG])
def test_eko502_k04_failure_flags_and_retries_on_cadence(mirror: Mirror, mode: str) -> None:
    rep = mirror.login(REP_A, ["rep"])
    mirror.link(rep, GRANT)
    mirror.calendar.modes["insert"] = mode
    mirror.calendar.hang_seconds = 6.0
    visit_id = plan(rep, make_customer(rep))
    mirror.run()
    assert flag(rep, visit_id) is True
    waits = WAITS if mode != gd.HANG else WAITS[:3]
    for wait in waits:
        attempts = len(mirror.calendar.all("insert"))
        assert due_after(mirror, visit_id) == wait
        mirror.clock.advance(seconds=wait - 1)
        mirror.run()
        assert len(mirror.calendar.all("insert")) == attempts, "attempted before the cadence"
        mirror.clock.advance(seconds=1)
        mirror.run()
        assert len(mirror.calendar.all("insert")) == attempts + 1
    rep = mirror.login(REP_A, ["rep"])  # the session's idle limit has passed
    assert flag(rep, visit_id) is True
    mirror.calendar.modes["insert"] = gd.ACCEPT
    mirror.clock.advance(seconds=WAITS[len(waits)] if len(waits) < len(WAITS) else 900)
    mirror.run()
    assert flag(rep, visit_id) is False


RETRY_AFTER = {"600": 600, "0": 30, "missing": 30, "100000": 24 * 60 * 60}


@pytest.mark.parametrize("asked", sorted(RETRY_AFTER))
def test_eko502_k04_rate_limit_waits_as_long_as_asked(mirror: Mirror, asked: str) -> None:
    rep = mirror.login(REP_A, ["rep"])
    mirror.link(rep, GRANT)
    mirror.calendar.script["insert"] = [gd.RATE_LIMIT]
    mirror.calendar.retry_after = None if asked == "missing" else asked
    visit_id = plan(rep, make_customer(rep))
    mirror.run()
    mirror.calendar.retry_after = None
    expected = RETRY_AFTER[asked]
    assert due_after(mirror, visit_id) == expected
    mirror.clock.advance(seconds=expected - 1)
    mirror.run()
    assert len(mirror.calendar.all("insert")) == 1
    mirror.clock.advance(seconds=1)
    mirror.run()
    assert len(mirror.calendar.all("insert")) == 2
    rep = mirror.login(REP_A, ["rep"])  # a session lasts 10 hours
    assert flag(rep, visit_id) is False


def test_eko502_k04_not_confirmed_within_a_minute_flags(mirror: Mirror) -> None:
    """An attempt in flight inside the first minute leaves the flag false; at 59 s it is still
    false, at 60 s the pass flags the visit."""
    rep = mirror.login(REP_A, ["rep"])
    mirror.link(rep, GRANT)
    mirror.calendar.modes["insert"] = gd.HANG
    mirror.calendar.hang_seconds = 20.0
    visit_id = plan(rep, make_customer(rep))
    committed = mirror.clock.now()
    worker = threading.Thread(target=mirror.run, daemon=True)
    worker.start()
    assert mirror.calendar.holding.wait(5)
    assert flag(rep, visit_id) is False
    mirror.clock.at = committed + timedelta(seconds=59)
    mirror.run()
    assert stored_flag(mirror.pg, visit_id) is not True
    mirror.clock.at = committed + timedelta(seconds=60)
    mirror.run()
    assert stored_flag(mirror.pg, visit_id) is True
    assert len(mirror.calendar.all("insert")) == 1, "the in-flight job was not taken twice"
    mirror.calendar.release.set()
    worker.join(30)


class WatchingProvider:
    """The application's provider; each `read_event` records the visit's stored flag first."""

    def __init__(self, inner: Any, mirror: Mirror, visit_id: str) -> None:
        self._inner = inner
        self._mirror = mirror
        self._visit_id = visit_id
        self.flags_at_read: list[bool | None] = []

    def __getattr__(self, name: str) -> Any:
        return getattr(self._inner, name)

    def read_event(self, credential: str, event_id: str) -> Any:
        self.flags_at_read.append(stored_flag(self._mirror.pg, self._visit_id))
        return self._inner.read_event(credential, event_id)


def test_eko502_k04_flag_cleared_only_by_latest_confirmation(mirror: Mirror) -> None:
    rep = mirror.login(REP_A, ["rep"])
    mirror.link(rep, GRANT)
    visit_id = plan(rep, make_customer(rep))
    mirror.run()
    mirror.calendar.script["patch"] = [gd.SERVER_ERROR]
    edit(rep, visit_id, start=("2026-11-30", "12:00"), end=("2026-11-30", "13:00"))
    mirror.run()
    assert flag(rep, visit_id) is True
    edit(rep, visit_id, start=("2026-11-30", "14:00"), end=("2026-11-30", "15:00"))
    mirror.clock.advance(seconds=30)
    watching = WatchingProvider(mirror.app.state.calendar_provider, mirror, visit_id)

    mirror.run(watching)

    # Change 1 confirmed while change 2 was queued: still flagged when change 2's job read.
    assert watching.flags_at_read == [True, True]
    assert flag(rep, visit_id) is False
    assert body_of(mirror, GRANT, visit_id)["start"]["dateTime"].startswith("2026-11-30T14:00")


def test_eko502_k04_catch_up_sends_latest_values(mirror: Mirror) -> None:
    rep = mirror.login(REP_A, ["rep"])
    mirror.link(rep, GRANT)
    mirror.calendar.modes = dict.fromkeys(gd.OPERATIONS, gd.SERVER_ERROR)
    visit_id = plan(rep, make_customer(rep))
    mirror.run()
    edit(rep, visit_id, start=("2026-11-30", "12:00"), end=("2026-11-30", "13:00"),
         own_address="Pierwsza edycja 1")  # fmt: skip
    mirror.run()
    edit(rep, visit_id, start=("2026-11-30", "16:00"), end=("2026-11-30", "17:00"),
         own_address="Druga edycja 2")  # fmt: skip
    assert flag(rep, visit_id) is True
    mirror.calendar.modes = dict.fromkeys(gd.OPERATIONS, gd.ACCEPT)
    mirror.clock.advance(minutes=20)
    mirror.run()

    stored = body_of(mirror, GRANT, visit_id)
    assert stored["start"]["dateTime"].startswith("2026-11-30T16:00")
    assert stored["location"] == "Druga edycja 2"
    wire = "\n".join(r.raw for r in mirror.calendar.all())
    assert "T12:00:00" not in wire and "Pierwsza edycja 1" not in wire
    assert flag(rep, visit_id) is False
    assert len(mirror.calendar.live(GRANT)) == 1


def test_eko502_k04_a_cancelled_visit_whose_delete_failed_keeps_the_flag(mirror: Mirror) -> None:
    rep = mirror.login(REP_A, ["rep"])
    mirror.link(rep, GRANT)
    visit_id = plan(rep, make_customer(rep))
    mirror.run()
    mirror.calendar.modes["delete"] = gd.SERVER_ERROR
    cancel(rep, visit_id)
    mirror.run()
    assert flag(rep, visit_id) is True
    assert read_state(rep, visit_id) == "cancelled"


def read_state(rep: Any, visit_id: str) -> str:
    state: str = rep.send("GET", f"/api/visits/{visit_id}").json()["state"]
    return state


def test_eko502_k04_first_link_runs_suspended_jobs_in_order(mirror: Mirror) -> None:
    rep = mirror.login(REP_A, ["rep"])
    customer_id = make_customer(rep)
    first = plan(rep, customer_id)
    edit(rep, first, start=("2026-11-30", "12:00"), end=("2026-11-30", "13:00"))
    second = plan(rep, customer_id, start=("2026-12-01", "10:00"), end=("2026-12-01", "11:00"))
    mirror.run()
    assert (flag(rep, first), flag(rep, second)) == (True, True)
    assert mirror.calendar.all() == []

    mirror.link(rep, GRANT)  # a first link: no confirmed event record
    assert status_of(rep) == {"status": "linked"}
    mirror.run()

    first_id = event_id_of(mirror.pg, first)
    operations = [
        (r.operation, (r.body or {}).get("id") or r.path.rsplit("/", 1)[-1])
        for r in mirror.calendar.all()
    ]
    of_first = [op for op, target in operations if target == first_id]
    assert of_first[0] == "insert", "the create runs before the update"
    assert body_of(mirror, GRANT, first)["start"]["dateTime"].startswith("2026-11-30T12:00")
    assert len(mirror.calendar.live(GRANT)) == 2
    assert (flag(rep, first), flag(rep, second)) == (False, False)


def test_eko502_k04_relink_with_confirmed_event_keeps_jobs_suspended(mirror: Mirror) -> None:
    rep = mirror.login(REP_A, ["rep"])
    mirror.link(rep, GRANT)
    customer_id = make_customer(rep)
    first = plan(rep, customer_id)
    mirror.run()
    assert (record(mirror.pg, first) or {}).get("state") == "confirmed"
    assert unlink(rep).status_code == 200
    edit(rep, first, start=("2026-11-30", "12:00"), end=("2026-11-30", "13:00"))
    second = plan(rep, customer_id, start=("2026-12-01", "10:00"), end=("2026-12-01", "11:00"))

    answer = mirror.link_answer(rep, "rt-k04-relink")
    assert (answer.status_code, answer.json()) == (200, {"status": "held"})
    assert status_of(rep) == {"status": "held"}
    found = link_of(mirror.pg, REP_A)
    assert found is not None and found["state"] == "held_unused"
    mirror.calendar.forget()
    mirror.double.forget()
    mirror.run()
    mirror.clock.advance(minutes=5)
    from app.data.calendar_events import CalendarEventStore
    from app.data.calendar_links import CalendarLinkStore
    from app.services.calendar_link_jobs import LinkJobs
    from app.services.calendar_relink import LinkComparisons

    database = mirror.app.state.database
    provider = mirror.app.state.calendar_provider
    jobs = LinkJobs(CalendarLinkStore(database), provider, sealer())
    # EKO-5-05 (C-12 A on #379): the worker's relink comparison runs too; the new grant reaches a
    # new account's empty calendar, which holds none of the owner's confirmed events.
    comparisons = LinkComparisons(
        CalendarLinkStore(database),
        CalendarEventStore(database, ENVIRONMENT),
        provider,
        sealer(),
        ENVIRONMENT,
    )
    for _ in range(2):
        jobs.run_once(mirror.clock.now())
        comparisons.run_once(mirror.clock.now())
        mirror.run()
        mirror.clock.advance(minutes=5)

    # Amended by declaration at gate 1 of EKO-5-05 (C-12 A on #379): "no request at all" reads
    # "no write; the comparison's refresh and one list only".
    assert mirror.calendar.writes() == []
    assert [r.operation for r in mirror.calendar.all()] == ["list"]
    assert {r.form.get("refresh_token") for r in mirror.double.refreshes()} == {"rt-k04-relink"}
    assert found == link_of(mirror.pg, REP_A), "the held link is not checked or used"
    assert (flag(rep, first), flag(rep, second)) == (True, True)
    assert jobs_of(mirror.pg, first) != [] and jobs_of(mirror.pg, second) != []
