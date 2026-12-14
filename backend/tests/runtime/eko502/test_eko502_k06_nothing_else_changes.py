"""EKO-5-02 K-06 (VIS-2, PRH-2; ADR-0006 *Recognising the application's events*; C-1 A, C-2 A,
Q-4 A, Q-A8 A): apart from the Unsynchronised flag, the event record and its jobs, the task changes
nothing — no visit state or Moved flag, notes, actions or customers; no other rep's links, grants
or events; no event without this visit's marker. The signature half is
`tests/static/test_eko502_k06_interface_signatures.py`. Runtime, on real PostgreSQL 18, the OIDC
stub and the Google test double; every value is synthetic.
"""

import json
from typing import Any

import pytest

from tests.runtime.eko301.conftest import REP_A, REP_B
from tests.runtime.eko404.conftest import body as action_body
from tests.runtime.eko404.conftest import create as create_action
from tests.runtime.eko404.conftest import created_id, own_note, visit_note
from tests.runtime.eko501.conftest import link_of, snapshot
from tests.runtime.eko502.conftest import (
    ENVIRONMENT,
    Mirror,
    cancel,
    edit,
    event_id_of,
    flag,
    jobs_of,
    make_customer,
    plan,
)
from tests.support import google_double as gd

pytestmark = pytest.mark.runtime

GRANT_A = "rt-k06-rep-a"
GRANT_B = "rt-k06-rep-b"
WORKER_TABLES = ("background_job", "calendar_event", "visit_calendar_sync")


def prepared(mirror: Mirror) -> tuple[Any, str, list[str]]:
    rep = mirror.login(REP_A, ["rep"])
    mirror.link(rep, GRANT_A)
    customer_id = make_customer(rep)
    visits = [
        plan(rep, customer_id, start=(f"2026-12-0{day}", "10:00"), end=(f"2026-12-0{day}", "11:00"))
        for day in range(1, 6)
    ]
    note_id = own_note(rep, customer_id)
    visit_note(rep, visits[0])
    created_id(create_action(rep, action_body(note_id)))
    return rep, customer_id, visits


def mutate_google(mirror: Mirror, event_id: str) -> None:
    mirror.calendar.edit(
        GRANT_A, event_id, start={"dateTime": "2026-12-02T15:00:00+01:00", "timeZone": "x"}
    )


def test_eko502_k06_tables_byte_equal_except_flag_and_jobs(mirror: Mirror) -> None:
    rep, _, visits = prepared(mirror)
    # Success, then every failure path of K-01, K-04 and K-05, each through the worker alone.
    before = snapshot(mirror.pg, without=WORKER_TABLES)
    mirror.run()
    assert snapshot(mirror.pg, without=WORKER_TABLES) == before

    edit(rep, visits[0], start=("2026-12-01", "12:00"), end=("2026-12-01", "13:00"))
    edit(rep, visits[1], start=("2026-12-02", "12:00"), end=("2026-12-02", "13:00"))
    edit(rep, visits[2], start=("2026-12-03", "12:00"), end=("2026-12-03", "13:00"))
    edit(rep, visits[3], start=("2026-12-04", "12:00"), end=("2026-12-04", "13:00"))
    cancel(rep, visits[4])
    mutate_google(mirror, event_id_of(mirror.pg, visits[1]))
    mirror.calendar.remove(GRANT_A, event_id_of(mirror.pg, visits[2]))
    mirror.calendar.script["patch"] = [gd.SERVER_ERROR, gd.BAD_REQUEST]
    mirror.calendar.script["delete"] = [gd.FORBIDDEN]
    before = snapshot(mirror.pg, without=WORKER_TABLES)
    for _ in range(3):
        mirror.run()
        mirror.clock.advance(minutes=1)
    after = snapshot(mirror.pg, without=WORKER_TABLES)
    # Rewritten by EKO-5-03 (Definition of done line 10; ADR-0006-C34 restated): the event deleted
    # in Google puts its Planned visit into Awaiting decision, a change of that one column; every
    # other row is byte-equal.
    deleted_in_google = [
        json.dumps({**json.loads(row), "awaiting_decision": True}, separators=(", ", ": "))
        if json.loads(row)["id"] == visits[2]
        else row
        for row in before["visit"]
    ]
    assert after == {**before, "visit": sorted(deleted_in_google)}
    assert any(flag(rep, v) for v in visits), "the failure paths were reached"


def test_eko502_k06_other_rep_untouched(mirror: Mirror) -> None:
    rep_a = mirror.login(REP_A, ["rep"])
    rep_b = mirror.login(REP_B, ["rep"])
    mirror.link(rep_a, GRANT_A)
    mirror.link(rep_b, GRANT_B)
    link_b = link_of(mirror.pg, REP_B)
    b_visit = plan(rep_b, make_customer(rep_b))
    mirror.run()
    calendar_b = mirror.calendar.snapshot(GRANT_B)
    mirror.double.forget()

    visit_id = plan(rep_a, make_customer(rep_a))
    mirror.calendar.script["insert"] = [gd.SERVER_ERROR]
    mirror.run()
    mirror.clock.advance(seconds=30)
    mirror.run()
    edit(rep_a, visit_id, start=("2026-11-30", "12:00"), end=("2026-11-30", "13:00"))
    cancel(rep_a, visit_id)
    mirror.run()

    assert link_of(mirror.pg, REP_B) == link_b
    assert mirror.calendar.snapshot(GRANT_B) == calendar_b
    assert {r.grant for r in mirror.calendar.all()} == {GRANT_A}
    assert GRANT_B not in [r.form.get("refresh_token") for r in mirror.double.refreshes()]
    assert flag(rep_b, b_visit) is False


def test_eko502_k06_unmarked_and_twin_events_untouched(mirror: Mirror) -> None:
    rep = mirror.login(REP_A, ["rep"])
    mirror.link(rep, GRANT_A)
    visit_id = plan(rep, make_customer(rep))
    mirror.run()
    own = mirror.calendar.of(GRANT_A)[event_id_of(mirror.pg, visit_id)]
    copied = {k: v for k, v in own.body.items() if k != "id"}
    hand_made = {k: v for k, v in copied.items() if k != "extendedProperties"}
    mirror.calendar.plant(GRANT_A, "handmade0001", hand_made)
    mirror.calendar.plant(GRANT_A, "twincopy0001", copied)
    assert f"{ENVIRONMENT}:{visit_id}" in str(copied["extendedProperties"])
    untouched = {
        k: (v.body, v.etag, v.status)
        for k, v in mirror.calendar.of(GRANT_A).items()
        if k in ("handmade0001", "twincopy0001")
    }

    edit(rep, visit_id, start=("2026-11-30", "12:00"), end=("2026-11-30", "13:00"))
    mirror.run()
    cancel(rep, visit_id)
    mirror.run()

    after = {
        k: (v.body, v.etag, v.status)
        for k, v in mirror.calendar.of(GRANT_A).items()
        if k in ("handmade0001", "twincopy0001")
    }
    assert after == untouched
    # Contrast: the application's own event under the stored identifier was changed and deleted.
    targets = {r.path.rsplit("/", 1)[-1] for r in mirror.calendar.writes() if r.method != "POST"}
    assert targets == {event_id_of(mirror.pg, visit_id)}
    assert not mirror.calendar.of(GRANT_A)[event_id_of(mirror.pg, visit_id)].live


def plant_transfer(mirror: Mirror, visit_id: str) -> None:
    mirror.pg.rows(
        "INSERT INTO visit_calendar_transfer (visit_id, from_owner_subject, reassigned_at) "
        "VALUES (%s, %s, '2026-11-12T08:00:00Z') RETURNING visit_id",
        (visit_id, REP_B),
    )


def test_eko502_k06_a_transfer_marked_visit_sends_nothing(mirror: Mirror) -> None:
    """Q-4 A, Q-A8 A (ADR-0006-C38): a visit with a transfer mark, and one whose event record names
    another owner than the visit's, get nothing sent from any visit job and are flagged; the
    transfer table is byte-equal."""
    rep = mirror.login(REP_A, ["rep"])
    mirror.link(rep, GRANT_A)
    customer_id = make_customer(rep)
    marked = plan(rep, customer_id)
    moved_away = plan(rep, customer_id, start=("2026-12-01", "10:00"), end=("2026-12-01", "11:00"))
    mirror.run()
    plant_transfer(mirror, marked)
    mirror.pg.rows(
        "UPDATE calendar_event SET owner_subject = %s WHERE visit_id = %s RETURNING id",
        (REP_B, moved_away),
    )
    marks = mirror.pg.rows("SELECT to_jsonb(t)::text FROM visit_calendar_transfer t ORDER BY 1")
    mirror.calendar.forget()
    mirror.double.forget()

    edit(rep, marked, start=("2026-11-30", "12:00"), end=("2026-11-30", "13:00"))
    edit(rep, moved_away, start=("2026-12-01", "12:00"), end=("2026-12-01", "13:00"))
    mirror.run()

    assert mirror.calendar.all() == []
    assert (flag(rep, marked), flag(rep, moved_away)) == (True, True)
    assert jobs_of(mirror.pg, marked) == [] and jobs_of(mirror.pg, moved_away) == []
    assert (
        mirror.pg.rows("SELECT to_jsonb(t)::text FROM visit_calendar_transfer t ORDER BY 1")
        == marks
    )
