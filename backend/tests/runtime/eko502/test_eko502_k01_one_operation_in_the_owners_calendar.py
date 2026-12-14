"""EKO-5-02 K-01 (VIS-1, VIS-6; ADR-0006 *Event content*, *Background work*, *Read before write*,
*Change detection*; C-2 A, G-1 A, G-4 A, Q-1 A, Q-3 A, Q-6 A; the addendum draft, sections 2, 3,
5 and 9): every visit change that alters something Google holds reaches the owner's own primary
calendar as exactly one operation of the right kind, with the event record written before the
first attempt and every update read first and conditional.

Two reps, both linked, each with a grant of their own; the double keeps one calendar per grant and
records which grant's access token each request carries. The worker's visit-job pass runs at the
test's instant. Runtime, on real PostgreSQL 18, the OIDC stub and the Google test double; every
value is synthetic.
"""

from typing import Any

import pytest

from tests.runtime.eko301.conftest import REP_A, REP_AND_MANAGER, REP_B
from tests.runtime.eko404.conftest import body as action_body
from tests.runtime.eko404.conftest import create as create_action
from tests.runtime.eko404.conftest import created_id, own_note, visit_note
from tests.runtime.eko502.conftest import (
    ENVIRONMENT,
    PHONE,
    Mirror,
    archive,
    body_of,
    cancel,
    customer_body,
    edit,
    edit_customer,
    event_id_of,
    event_of,
    flag,
    jobs_of,
    make_customer,
    plan,
    read,
    record,
    reschedule,
    restore,
    stored_flag,
)
from tests.support import google_double as gd
from tests.support.eko302_nip import valid_nip

pytestmark = pytest.mark.runtime

GRANT_A = "rt-k01-rep-a"
GRANT_B = "rt-k01-rep-b"


def two_linked_reps(mirror: Mirror) -> tuple[Any, Any]:
    rep_a = mirror.login(REP_A, ["rep"])
    rep_b = mirror.login(REP_B, ["rep"])
    mirror.link(rep_a, GRANT_A)
    mirror.link(rep_b, GRANT_B)
    return rep_a, rep_b


def marker_values(body: dict[str, Any]) -> list[str]:
    private = body.get("extendedProperties", {}).get("private", {})
    return [str(v) for v in private.values()]


def planned_and_mirrored(mirror: Mirror, rep: Any, **fields: Any) -> tuple[str, str]:
    customer_id = make_customer(rep)
    visit_id = plan(rep, customer_id, **fields)
    mirror.run()
    return customer_id, visit_id


def test_eko502_k01_plan_creates_one_marked_event_in_owners_calendar(mirror: Mirror) -> None:
    rep_a, rep_b = two_linked_reps(mirror)
    before_b = mirror.calendar.snapshot(GRANT_B)
    customer_id = make_customer(rep_a)
    visit_id = plan(rep_a, customer_id)

    # The record is in the database before the double receives the create.
    found = record(mirror.pg, visit_id)
    assert found is not None
    assert (found["owner_subject"], found["state"]) == (REP_A, "pending")
    assert mirror.calendar.all() == []

    mirror.run()

    inserts = mirror.calendar.all("insert")
    assert [(r.grant, r.body["id"]) for r in inserts] == [(GRANT_A, found["event_id"])]
    live = mirror.calendar.live(GRANT_A)
    assert list(live) == [found["event_id"]]
    assert f"{ENVIRONMENT}:{visit_id}" in marker_values(live[found["event_id"]].body)
    assert {r.grant for r in mirror.calendar.all()} == {GRANT_A}
    assert mirror.calendar.snapshot(GRANT_B) == before_b
    confirmed = record(mirror.pg, visit_id)
    assert confirmed is not None and confirmed["state"] == "confirmed"
    assert flag(rep_a, visit_id) is False

    # Contrast: the same plan by rep B lands in B's calendar; A's stays byte-equal.
    before_a = mirror.calendar.snapshot(GRANT_A)
    visit_b = plan(rep_b, make_customer(rep_b))
    mirror.run()
    record_b = record(mirror.pg, visit_b)
    assert record_b is not None and record_b["owner_subject"] == REP_B
    assert list(mirror.calendar.live(GRANT_B)) == [record_b["event_id"]]
    assert mirror.calendar.snapshot(GRANT_A) == before_a


def test_eko502_k01_rep_and_manager_gets_their_own_calendar(mirror: Mirror) -> None:
    both = mirror.login(REP_AND_MANAGER, ["rep", "manager"])
    rep_a = mirror.login(REP_A, ["rep"])
    mirror.link(both, "rt-k01-both")
    mirror.link(rep_a, GRANT_A)
    visit_id = plan(both, make_customer(both))
    mirror.run()
    found = record(mirror.pg, visit_id)
    assert found is not None and found["owner_subject"] == REP_AND_MANAGER
    assert list(mirror.calendar.live("rt-k01-both")) == [found["event_id"]]
    assert mirror.calendar.live(GRANT_A) == {}


def test_eko502_k01_two_visits_and_a_double_submit_give_two_events_each(mirror: Mirror) -> None:
    rep_a, _ = two_linked_reps(mirror)
    customer_id = make_customer(rep_a)
    first = plan(rep_a, customer_id)
    second = plan(rep_a, customer_id)
    mirror.run()
    ids = [event_id_of(mirror.pg, v) for v in (first, second)]
    assert len(set(ids)) == 2
    assert sorted(mirror.calendar.live(GRANT_A)) == sorted(ids)


def test_eko502_k01_move_reads_then_updates_on_read_version(mirror: Mirror) -> None:
    rep_a, _ = two_linked_reps(mirror)
    _, visit_id = planned_and_mirrored(mirror, rep_a)
    mirror.calendar.forget()

    edit(rep_a, visit_id, start=("2026-11-30", "12:00"), end=("2026-11-30", "13:30"))
    mirror.run()

    requests = mirror.calendar.all()
    assert [r.operation for r in requests] == ["get", "patch"]
    read_answer_etag = mirror.calendar.all("get")[0]
    patch = requests[1]
    stored = event_of(mirror, GRANT_A, visit_id)
    assert stored is not None
    # The write is conditional on the version the job's own read returned.
    assert patch.headers.get("If-Match")
    assert patch.headers["If-Match"] != stored.etag
    assert read_answer_etag.grant == GRANT_A
    assert stored.body["start"]["dateTime"].startswith("2026-11-30T12:00:00")
    assert stored.body["end"]["dateTime"].startswith("2026-11-30T13:30:00")
    assert flag(rep_a, visit_id) is False

    # A reschedule is a move too.
    mirror.calendar.forget()
    reschedule(rep_a, visit_id, ("2026-12-01", "08:00"), ("2026-12-01", "09:00"))
    mirror.run()
    assert [r.operation for r in mirror.calendar.all()] == ["get", "patch"]
    assert body_of(mirror, GRANT_A, visit_id)["start"]["dateTime"].startswith("2026-12-01T08:00")


def visit_row(mirror: Mirror, visit_id: str) -> list[Any]:
    return mirror.pg.rows("SELECT to_jsonb(v)::text FROM visit v WHERE id = %s", (visit_id,))


GOOGLE_SIDE = {
    "time-changed-in-google": "time",
    "cancelled-in-google": "cancel",
    "absent-in-google": "remove",
    "changed-between-read-and-write": "race",
}


@pytest.mark.parametrize("case", sorted(GOOGLE_SIDE))
def test_eko502_k01_update_meets_google_change_gone_or_refused(mirror: Mirror, case: str) -> None:
    """Rewritten by EKO-5-03 (Definition of done line 10; ADR-0006-C34 restated): the interim
    "ends unsent" answers are lifted for a Planned visit. A Google time change earlier than the
    application's edit loses to it (*Conflict rule*); a cancelled or absent event puts the visit
    into Awaiting decision; a refused version goes back to the read."""
    rep_a, _ = two_linked_reps(mirror)
    _, visit_id = planned_and_mirrored(mirror, rep_a)
    found = record(mirror.pg, visit_id)
    assert found is not None
    event_id = found["event_id"]
    kind = GOOGLE_SIDE[case]
    if kind == "time":
        mirror.calendar.edit(
            GRANT_A,
            event_id,
            start={"dateTime": "2026-11-30T15:00:00+01:00", "timeZone": "Europe/Warsaw"},
        )
    elif kind == "cancel":
        mirror.calendar.cancel(GRANT_A, event_id)
    elif kind == "remove":
        mirror.calendar.remove(GRANT_A, event_id)
    else:
        mirror.calendar.script["patch"] = [gd.CHANGED_BEFORE_WRITE]
    at_google = mirror.calendar.snapshot(GRANT_A)
    edit(rep_a, visit_id, start=("2026-11-30", "12:00"), end=("2026-11-30", "13:00"))
    visit_before = visit_row(mirror, visit_id)
    mirror.calendar.forget()

    mirror.run()

    assert jobs_of(mirror.pg, visit_id) == []
    stored = mirror.calendar.of(GRANT_A).get(event_id)
    if kind in ("time", "race"):
        # The application's later edit is written; a refused version was read again first.
        assert stored is not None
        assert stored.body["start"]["dateTime"].startswith("2026-11-30T12:00")
        expected = ["get", "patch"] if kind == "time" else ["get", "patch", "get", "patch"]
        assert [r.operation for r in mirror.calendar.all()] == expected
        assert stored_flag(mirror.pg, visit_id) is False
        assert visit_row(mirror, visit_id) == visit_before
        state = "planned"
    else:
        assert mirror.calendar.snapshot(GRANT_A) == at_google
        assert [r.operation for r in mirror.calendar.all()] == ["get"]
        state = "awaiting_decision"
    shown = read(rep_a, visit_id)
    assert (shown["state"], shown["moved"]) == (state, True)


def test_eko502_k01_contrast_a_colour_change_in_google_lets_the_update_through(
    mirror: Mirror,
) -> None:
    rep_a, _ = two_linked_reps(mirror)
    _, visit_id = planned_and_mirrored(mirror, rep_a)
    found = record(mirror.pg, visit_id)
    assert found is not None
    mirror.calendar.edit(GRANT_A, found["event_id"], colorId="5")
    edit(rep_a, visit_id, start=("2026-11-30", "12:00"), end=("2026-11-30", "13:00"))
    mirror.calendar.forget()
    mirror.run()
    assert [r.operation for r in mirror.calendar.all()] == ["get", "patch"]
    stored = body_of(mirror, GRANT_A, visit_id)
    assert stored["start"]["dateTime"].startswith("2026-11-30T12:00")
    assert flag(rep_a, visit_id) is False


def test_eko502_k01_cancel_and_archive_delete_the_event(mirror: Mirror) -> None:
    rep_a, _ = two_linked_reps(mirror)
    customer_id = make_customer(rep_a)
    planned_cancel = plan(rep_a, customer_id)
    held_cancel = plan(
        rep_a, customer_id, start=("2026-11-13", "09:00"), end=("2026-11-13", "10:00")
    )
    other = make_customer(rep_a, "Gospodarstwo Archiwalne 502")
    archived_planned = plan(rep_a, other)
    archived_held = plan(rep_a, other, start=("2026-11-13", "11:00"), end=("2026-11-13", "12:00"))
    mirror.run()
    visits = (planned_cancel, held_cancel, archived_planned, archived_held)
    ids = {v: event_id_of(mirror.pg, v) for v in visits}
    assert sorted(mirror.calendar.live(GRANT_A)) == sorted(ids.values())

    cancel(rep_a, planned_cancel)
    mirror.clock.advance(days=2)  # both 2026-11-13 visits are Held now
    rep_a = mirror.login(REP_A, ["rep"])  # a session lasts 10 hours
    cancel(rep_a, held_cancel)  # "did not happen"
    archive(rep_a, other)
    mirror.calendar.forget()
    mirror.run()

    live = mirror.calendar.live(GRANT_A)
    assert set(live) == {ids[archived_held]}, "archive leaves a Held visit's event alone"
    deleted = {r.path.rsplit("/", 1)[-1] for r in mirror.calendar.all("delete")}
    assert deleted == {ids[planned_cancel], ids[held_cancel], ids[archived_planned]}
    for visit_id in (planned_cancel, held_cancel, archived_planned):
        found = record(mirror.pg, visit_id)
        assert found is not None and found["state"] == "deleted"
        assert flag(rep_a, visit_id) is False

    # Restoring the archived customer queues nothing.
    restore(rep_a, other)
    mirror.calendar.forget()
    mirror.run()
    assert mirror.calendar.all() == []
    assert jobs_of(mirror.pg, archived_planned) == []


def test_eko502_k01_customer_change_updates_events(mirror: Mirror) -> None:
    rep_a, _ = two_linked_reps(mirror)
    customer_id = make_customer(rep_a)
    planned_visit = plan(rep_a, customer_id)
    held_visit = plan(
        rep_a, customer_id, start=("2026-11-13", "09:00"), end=("2026-11-13", "10:00")
    )
    cancelled_visit = plan(
        rep_a, customer_id, start=("2026-12-02", "09:00"), end=("2026-12-02", "10:00")
    )
    mirror.run()
    cancel(rep_a, cancelled_visit)
    mirror.run()
    mirror.clock.advance(days=2)
    rep_a = mirror.login(REP_A, ["rep"])  # a session lasts 10 hours
    mirror.calendar.forget()

    edit_customer(rep_a, customer_id, customer_body("Gospodarstwo Nowa Nazwa"))
    mirror.run()

    patches = mirror.calendar.all("patch")
    planned_event = event_id_of(mirror.pg, planned_visit)
    assert [r.path.rsplit("/", 1)[-1] for r in patches] == [planned_event]
    assert body_of(mirror, GRANT_A, planned_visit)["summary"] == "Wizyta: Gospodarstwo Nowa Nazwa"
    assert body_of(mirror, GRANT_A, held_visit)["summary"] == "Wizyta: Gospodarstwo Testowe 502"


def test_eko502_k01_no_op_change_sends_nothing(mirror: Mirror) -> None:
    rep_a, _ = two_linked_reps(mirror)
    nip = valid_nip(502)
    customer_id = make_customer(rep_a, tax_id=nip)
    visit_id = plan(rep_a, customer_id)
    mirror.run()
    mirror.calendar.forget()

    edit(rep_a, visit_id)  # the whole visit as it is
    edit_customer(rep_a, customer_id, customer_body(tax_id=valid_nip(503)))
    edit_customer(
        rep_a,
        customer_id,
        customer_body(
            tax_id=valid_nip(503),
            contacts=[
                {"kind": "phone", "value": PHONE, "primary": True, "note": "tylko rano"},
                {"kind": "email", "value": "k01@example.invalid"},
            ],
        ),
    )
    note_id = own_note(rep_a, customer_id)
    visit_note(rep_a, visit_id)
    created_id(create_action(rep_a, action_body(note_id)))
    cancel(rep_a, visit_id)
    mirror.run()
    mirror.calendar.forget()
    cancel(rep_a, visit_id)  # a repeated cancel

    jobs_before = jobs_of(mirror.pg, visit_id)
    mirror.run()
    assert jobs_before == []
    assert mirror.calendar.all() == []


CHANGES = {
    "end-time": lambda rep, v, c: edit(rep, v, end=("2026-11-30", "11:30")),
    "own-address": lambda rep, v, c: edit(rep, v, own_address="Pole przy drodze 7"),
    "primary-phone": lambda rep, v, c: edit_customer(
        rep,
        c,
        customer_body(contacts=[{"kind": "phone", "value": "+48600555444", "primary": True}]),
    ),
}


@pytest.mark.parametrize("change", sorted(CHANGES))
def test_eko502_k01_contrast_one_changed_field_sends_exactly_one_update(
    mirror: Mirror, change: str
) -> None:
    rep_a, _ = two_linked_reps(mirror)
    customer_id = make_customer(rep_a)
    visit_id = plan(rep_a, customer_id)
    mirror.run()
    mirror.calendar.forget()
    CHANGES[change](rep_a, visit_id, customer_id)
    mirror.run()
    assert [r.operation for r in mirror.calendar.writes()] == ["patch"]


def test_eko502_k01_two_quick_edits_leave_the_second_values(mirror: Mirror) -> None:
    rep_a, _ = two_linked_reps(mirror)
    _, visit_id = planned_and_mirrored(mirror, rep_a)
    edit(rep_a, visit_id, start=("2026-11-30", "12:00"), end=("2026-11-30", "13:00"))
    edit(rep_a, visit_id, start=("2026-11-30", "14:00"), end=("2026-11-30", "15:00"))
    mirror.run()
    stored = body_of(mirror, GRANT_A, visit_id)
    assert stored["start"]["dateTime"].startswith("2026-11-30T14:00")
    assert flag(rep_a, visit_id) is False


def test_eko502_k01_cancel_while_the_create_is_pending_leaves_no_event(mirror: Mirror) -> None:
    rep_a, _ = two_linked_reps(mirror)
    visit_id = plan(rep_a, make_customer(rep_a))
    cancel(rep_a, visit_id)
    mirror.run()
    assert mirror.calendar.all() == []
    assert mirror.calendar.live(GRANT_A) == {}
    assert jobs_of(mirror.pg, visit_id) == []
    assert flag(rep_a, visit_id) is False


def test_eko502_k01_a_visit_from_before_the_release_is_queued_once_as_if_planned(
    mirror: Mirror,
) -> None:
    """Q-3 A, Q-A9 A: an open Planned visit with no event record is queued by the worker once;
    a cancelled one and a Held one are not."""
    rep_a, _ = two_linked_reps(mirror)
    customer_id = make_customer(rep_a)
    rows = {}
    for label, starts, cancelled in (
        ("open", "2026-11-30T09:00:00Z", False),
        ("cancelled", "2026-11-30T11:00:00Z", True),
        ("held", "2026-11-01T09:00:00Z", False),
    ):
        rows[label] = mirror.pg.rows(
            "INSERT INTO visit (id, customer_id, owner_subject, starts_at, ends_at, cancelled) "
            "VALUES (gen_random_uuid(), %s, %s, %s, %s::timestamptz + interval '1 hour', %s) "
            "RETURNING id::text",
            (customer_id, REP_A, starts, starts, cancelled),
        )[0][0]
    mirror.run()
    mirror.run()
    found = record(mirror.pg, rows["open"])
    assert found is not None and found["state"] == "confirmed"
    assert list(mirror.calendar.live(GRANT_A)) == [found["event_id"]]
    assert record(mirror.pg, rows["cancelled"]) is None
    assert record(mirror.pg, rows["held"]) is None
    assert len(mirror.calendar.all("insert")) == 1


def test_eko502_k01_delete_of_an_absent_event_is_done(mirror: Mirror) -> None:
    """Q-6 A: a delete answered absent ends as confirmed and clears the flag."""
    rep_a, _ = two_linked_reps(mirror)
    _, visit_id = planned_and_mirrored(mirror, rep_a)
    found = record(mirror.pg, visit_id)
    assert found is not None
    mirror.calendar.remove(GRANT_A, found["event_id"])
    cancel(rep_a, visit_id)
    mirror.run()
    assert [r.operation for r in mirror.calendar.all("delete")] == ["delete"]
    done = record(mirror.pg, visit_id)
    assert done is not None and done["state"] == "deleted"
    assert flag(rep_a, visit_id) is False


def test_eko502_k01_event_record_exists_when_create_unanswered(mirror: Mirror) -> None:
    rep_a, _ = two_linked_reps(mirror)
    mirror.calendar.script["insert"] = [gd.STORE_AND_DROP]
    visit_id = plan(rep_a, make_customer(rep_a))
    mirror.run()
    found = record(mirror.pg, visit_id)
    assert found is not None
    assert found["owner_subject"] == REP_A
    assert found["state"] == "pending"
    assert found["create_sent_at"] is not None
    assert list(mirror.calendar.live(GRANT_A)) == [found["event_id"]]
    assert stored_flag(mirror.pg, visit_id) is True
