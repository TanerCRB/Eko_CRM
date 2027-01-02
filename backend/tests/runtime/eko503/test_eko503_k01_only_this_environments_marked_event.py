"""EKO-5-03 K-01 (VIS-2, PRH-2; ADR-0006 *Recognising the application's events*, *Twins*,
*Ownership*; the draft addendum, section 3, Q-A1 A): only this environment's marked event, under the
identifier stored for a visit of the calendar's own owner, is synchronised.

The double is made leaky where a filtering Google would never return the planted event, so the
application's own matching is what the test sees; a separate wire assertion proves the filter is
asked for. Runtime, on real PostgreSQL 18, the OIDC stub and the Google test double; every value is
synthetic.
"""

import uuid
from datetime import UTC, timedelta
from typing import Any

import pytest

from tests.runtime.eko301.conftest import MANAGER, REP_A, REP_B
from tests.runtime.eko502.conftest import ENVIRONMENT, Mirror, edit, record
from tests.runtime.eko503.conftest import (
    ENVIRONMENT_KEY,
    NEVER_LISTED,
    During,
    awaiting,
    mirrored,
    naming,
    plant,
    poll,
    stored_times,
    visit_row,
    wall,
)

pytestmark = pytest.mark.runtime

GRANT_A = "rt-k01-503-rep-a"
GRANT_B = "rt-k01-503-rep-b"
MOVED_START = wall("2026-11-30T15:00:00+01:00")
MOVED_END = wall("2026-11-30T16:00:00+01:00")
OTHER_ENVIRONMENT = "eko503-elsewhere"
PLANTED_ID = "k01planted0000000000000000"


def linked(mirror: Mirror, subject: str = REP_A, grant: str = GRANT_A) -> Any:
    rep = mirror.login(subject, ["rep"])
    mirror.link(rep, grant)
    return rep


def private(marker: str | None, environment: str | None) -> dict[str, Any]:
    found: dict[str, str] = {}
    if marker is not None:
        found["eko"] = marker
    if environment is not None:
        found[ENVIRONMENT_KEY] = environment
    return {"extendedProperties": {"private": found}} if found else {}


def planted_body(mirror: Mirror, event_id: str, **extra: Any) -> dict[str, Any]:
    """The application event's own title, location and description, at the moved time."""
    own = mirror.calendar.of(GRANT_A)[event_id].body
    copied: dict[str, Any] = {k: own[k] for k in ("summary", "location", "description") if k in own}
    return {**copied, "start": MOVED_START, "end": MOVED_END, **extra}


def plant_case(mirror: Mirror, case: str, visit_id: str, event_id: str) -> str:
    """The planted event of each case, in A's calendar, at the moved time; its identifier. An
    event of another identifier is planted beside the application's; a marker of another
    environment, or differing only in case or by trailing whitespace, is put on the application's
    own event, under the stored identifier, so the identifier alone cannot tell it apart."""
    marker = f"{ENVIRONMENT}:{visit_id}"
    foreign = {
        "other-environment": private(f"{OTHER_ENVIRONMENT}:{visit_id}", OTHER_ENVIRONMENT),
        "marker-case": private(f"{ENVIRONMENT.upper()}:{visit_id}", ENVIRONMENT),
        "marker-whitespace": private(f"{marker} ", ENVIRONMENT),
    }
    if case in foreign:
        mirror.calendar.edit(
            GRANT_A, event_id, start=MOVED_START, end=MOVED_END, **foreign[case]
        )  # fmt: skip
        return event_id
    beside = {
        "unmarked": private(None, ENVIRONMENT),
        "hand-made": {},
        "twin": private(marker, ENVIRONMENT),
    }
    mirror.calendar.plant(GRANT_A, PLANTED_ID, planted_body(mirror, event_id, **beside[case]))
    return PLANTED_ID


CASES = (
    "unmarked", "hand-made", "other-environment", "marker-case", "marker-whitespace", "twin",
)  # fmt: skip


@pytest.mark.parametrize("case", CASES)
def test_eko503_k01_a_planted_event_changes_nothing_across_polls(mirror: Mirror, case: str) -> None:
    rep = linked(mirror)
    visit_id, event_id = mirrored(mirror, rep)
    planted = plant_case(mirror, case, visit_id, event_id)
    stored = mirror.calendar.of(GRANT_A)[planted]
    seen = (stored.etag, stored.updated)
    before = visit_row(mirror, visit_id)
    mirror.calendar.leaky = True
    mirror.calendar.forget()

    for _ in range(2):
        poll(mirror)
        mirror.clock.advance(minutes=2)

    assert mirror.calendar.lists(), "no poll listed the calendar"
    assert visit_row(mirror, visit_id) == before
    assert awaiting(mirror, visit_id) is False
    assert naming(mirror.calendar, planted) == []
    assert (stored.etag, stored.updated) == seen
    assert mirror.calendar.writes() == []


def test_eko503_k01_contrast_the_stored_identifier_with_the_marker_is_applied(
    mirror: Mirror,
) -> None:
    rep = linked(mirror)
    visit_id, event_id = mirrored(mirror, rep)
    mirror.calendar.leaky = True
    # The twin case changed in its one element: the stored identifier.
    mirror.calendar.edit(GRANT_A, event_id, start=MOVED_START, end=MOVED_END)

    poll(mirror)

    starts, ends = stored_times(mirror, visit_id)
    assert (starts.isoformat(), ends.isoformat()) == (
        "2026-11-30T14:00:00+00:00", "2026-11-30T15:00:00+00:00",
    )  # fmt: skip
    assert awaiting(mirror, visit_id) is False


def test_eko503_k01_another_owners_event_in_this_calendar_changes_nothing(mirror: Mirror) -> None:
    rep_a = linked(mirror)
    rep_b = linked(mirror, REP_B, GRANT_B)
    visit_a, _ = mirrored(mirror, rep_a)
    visit_b, event_b = mirrored(mirror, rep_b)
    marker_b = f"{ENVIRONMENT}:{visit_b}"
    # B's event, under B's stored identifier and marker, found in A's calendar, moved.
    mirror.calendar.plant(GRANT_A, event_b, {
        "summary": "x", "start": MOVED_START, "end": MOVED_END, **private(marker_b, ENVIRONMENT),
    })  # fmt: skip
    stored = mirror.calendar.of(GRANT_A)[event_b]
    seen = (stored.etag, stored.updated)
    before = {v: visit_row(mirror, v) for v in (visit_a, visit_b)}
    mirror.calendar.leaky = True
    mirror.calendar.forget()

    for _ in range(2):
        poll(mirror)
        mirror.clock.advance(minutes=2)

    assert {v: visit_row(mirror, v) for v in (visit_a, visit_b)} == before
    assert awaiting(mirror, visit_b) is False
    assert [r for r in naming(mirror.calendar, event_b) if r.grant == GRANT_A] == []
    assert (stored.etag, stored.updated) == seen
    # Contrast: the same move in B's own calendar is applied to B's visit.
    mirror.calendar.edit(GRANT_B, event_b, start=MOVED_START, end=MOVED_END)
    poll(mirror)
    assert visit_row(mirror, visit_b) != before[visit_b]


def test_eko503_k01_wire_every_list_page_filters_on_the_environment_key(mirror: Mirror) -> None:
    rep = linked(mirror)
    found = [mirrored(mirror, rep, start=(f"2026-12-0{d}", "10:00"), end=(f"2026-12-0{d}", "11:00"))
             for d in range(1, 4)]  # fmt: skip
    mirror.calendar.page_size = 1
    last_visit, last_event = sorted(found, key=lambda pair: pair[1])[-1]
    mirror.calendar.edit(
        GRANT_A, last_event, start=wall("2026-12-03T15:00:00+01:00"),
        end=wall("2026-12-03T16:00:00+01:00"),
    )  # fmt: skip
    mirror.calendar.forget()
    # The window's lower bound: the poll's own instant less one day (amendment of 2026-12-14).
    window = (mirror.clock.now() - timedelta(days=1)).astimezone(UTC).isoformat()

    poll(mirror)

    lists = mirror.calendar.lists()
    assert len(lists) == 3, [r.query for r in lists]
    assert [r.params.get("pageToken") for r in lists] == [None, ["1"], ["2"]]
    for request in lists:
        assert request.params["privateExtendedProperty"] == [f"{ENVIRONMENT_KEY}={ENVIRONMENT}"]
        assert request.params.get("timeMin") == [window]
        [fields] = request.params["fields"]
        for absent in NEVER_LISTED:
            assert absent not in fields, (absent, fields)
        assert "nextPageToken" in fields and "updated" in fields and "etag" in fields
    # The tracked event on the last page is applied and never read directly.
    assert mirror.calendar.direct_reads() == []
    assert stored_times(mirror, last_visit)[0].isoformat() == "2026-12-03T14:00:00+00:00"


def test_eko503_k01_wire_every_create_and_update_carries_the_environment_key(
    mirror: Mirror,
) -> None:
    rep = linked(mirror)
    visit_id, _ = mirrored(mirror, rep)
    edit(rep, visit_id, start=("2026-11-30", "12:00"), end=("2026-11-30", "13:00"))
    mirror.run()

    writes = [r for r in mirror.calendar.all() if r.operation in ("insert", "patch")]
    assert {r.operation for r in writes} == {"insert", "patch"}
    for request in writes:
        assert request.body["extendedProperties"]["private"] == {
            "eko": f"{ENVIRONMENT}:{visit_id}", ENVIRONMENT_KEY: ENVIRONMENT,
        }, request.operation  # fmt: skip


def test_eko503_k01_edge_an_event_written_before_the_release_is_read_then_rewritten_once(
    mirror: Mirror,
) -> None:
    rep = linked(mirror)
    visit_id, event_id = mirrored(mirror, rep)
    stored = mirror.calendar.of(GRANT_A)[event_id]
    # As EKO-5-02 wrote it: the marker alone.
    stored.body["extendedProperties"] = {"private": {"eko": f"{ENVIRONMENT}:{visit_id}"}}
    before = visit_row(mirror, visit_id)
    mirror.calendar.forget()

    poll(mirror)

    assert len(mirror.calendar.direct_reads(event_id)) == 1
    assert visit_row(mirror, visit_id) == before
    assert awaiting(mirror, visit_id) is False
    mirror.run()
    [rewrite] = mirror.calendar.all("patch")
    assert rewrite.body["extendedProperties"]["private"][ENVIRONMENT_KEY] == ENVIRONMENT
    assert rewrite.body["start"] == wall("2026-11-30T10:00:00+01:00")
    assert visit_row(mirror, visit_id) == before
    mirror.calendar.forget()
    mirror.clock.advance(minutes=2)
    poll(mirror)
    mirror.run()
    assert mirror.calendar.direct_reads(event_id) == []
    assert mirror.calendar.all("patch") == []


def test_eko503_k01_edge_a_marked_event_of_an_unknown_visit_is_left_alone(mirror: Mirror) -> None:
    rep = linked(mirror)
    visit_id, _ = mirrored(mirror, rep)
    orphan_marker = f"{ENVIRONMENT}:{uuid.uuid4()}"
    mirror.calendar.plant(GRANT_A, PLANTED_ID, {
        "start": MOVED_START, "end": MOVED_END, **private(orphan_marker, ENVIRONMENT),
    })  # fmt: skip
    before = visit_row(mirror, visit_id)
    visits = mirror.pg.rows("SELECT count(*) FROM visit")
    mirror.calendar.forget()

    poll(mirror)

    assert naming(mirror.calendar, PLANTED_ID) == []
    assert PLANTED_ID in mirror.calendar.live(GRANT_A)
    assert mirror.pg.rows("SELECT count(*) FROM visit") == visits
    assert visit_row(mirror, visit_id) == before


def test_eko503_k01_edge_an_event_due_for_removal_changes_no_visit(mirror: Mirror) -> None:
    rep = linked(mirror)
    visit_id, event_id = mirrored(mirror, rep)
    plant(mirror, visit_id, "removal-only")
    mirror.calendar.edit(GRANT_A, event_id, start=MOVED_START, end=MOVED_END)
    before = visit_row(mirror, visit_id)

    poll(mirror)
    mirror.calendar.remove(GRANT_A, event_id)
    mirror.clock.advance(minutes=2)
    poll(mirror)

    assert visit_row(mirror, visit_id) == before
    assert awaiting(mirror, visit_id) is False
    found = record(mirror.pg, visit_id)
    assert found is not None and found["state"] == "confirmed"


ROWS_OF = {
    "visit": "SELECT to_jsonb(t)::text FROM visit t WHERE id = %s",
    "calendar_event": "SELECT to_jsonb(t)::text FROM calendar_event t WHERE visit_id = %s",
    "visit_calendar_transfer":
        "SELECT to_jsonb(t)::text FROM visit_calendar_transfer t WHERE visit_id = %s",
}  # fmt: skip


def rows_of(mirror: Mirror, visit_id: str) -> dict[str, list[str]]:
    """The visit, its event record and its transfer mark, every column as text."""
    return {
        table: sorted(str(r[0]) for r in mirror.pg.rows(query, (visit_id,)))
        for table, query in ROWS_OF.items()
    }


REASSIGNMENTS = {"a-to-b": (REP_B,), "a-to-b-to-a": (REP_B, REP_A)}


@pytest.mark.parametrize("moves", sorted(REASSIGNMENTS))
@pytest.mark.parametrize("change", ["move", "delete"])
@pytest.mark.parametrize("path", ["poll", "job"])
def test_eko503_k01_a_reassignment_between_the_read_and_the_write_takes_no_google_change(
    mirror: Mirror, path: str, change: str, moves: str
) -> None:
    """The visit is A's when the poll or the update job reads; a manager moves its customer to B,
    or to B and back to A (the mark stays, the owner equals the record's again), before the write.
    A's calendar change never reaches the visit: the visit, its event record and its transfer
    mark are byte-equal to what the reassignment left, and nothing is written to the calendar
    (S-01 of the fix round; C43 as amended on 2026-12-14)."""
    rep = linked(mirror)
    mirror.login(REP_B, ["rep"])
    manager = mirror.login(MANAGER, ["manager"])
    visit_id, event_id = mirrored(mirror, rep)
    if path == "job":
        mirror.clock.advance(minutes=1)
        edit(rep, visit_id, start=("2026-11-30", "12:00"), end=("2026-11-30", "13:00"))
    later = mirror.clock.now() + timedelta(seconds=1)
    if change == "move":
        mirror.calendar.edit(GRANT_A, event_id, start=MOVED_START, end=MOVED_END, at=later)
    else:
        mirror.calendar.remove(GRANT_A, event_id)
    [[customer_id]] = mirror.pg.rows("SELECT customer_id FROM visit WHERE id = %s", (visit_id,))
    left: dict[str, dict[str, list[str]]] = {}

    def reassign() -> None:
        for target in REASSIGNMENTS[moves]:
            response = manager.send(
                "POST", "/api/customers/reassign",
                json={"customer_ids": [str(customer_id)], "target": target},
            )  # fmt: skip
            assert response.status_code == 204, response.text[:300]
        left["rows"] = rows_of(mirror, visit_id)
        mirror.calendar.forget()

    provider = mirror.app.state.calendar_provider
    if path == "poll":
        poll(mirror, During(provider, "list_events", reassign))
    else:
        mirror.run(During(provider, "read_event", reassign))

    assert left, "the reassignment never ran"
    assert left["rows"]["visit_calendar_transfer"] == [], "a mark is written no more (EKO-5-06)"
    assert len(left["rows"]["calendar_event"]) > 1, "no event record for the new owner"
    now = rows_of(mirror, visit_id)
    if path == "job":
        # The job pass goes on to the work the reassignment queued; the visit is untouched.
        assert now["visit"] == left["rows"]["visit"]
    else:
        assert now == left["rows"]
    assert awaiting(mirror, visit_id) is False
    # Nothing but the old event's own deletion may be sent: never a change of it.
    assert [r for r in mirror.calendar.writes() if r.operation == "patch"] == []
