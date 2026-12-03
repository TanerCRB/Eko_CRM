"""EKO-4-06 K-01 (CUS-9, VIS-10; gate 1 G-1 A, Q-A A, Q-C A; the EKO-4-06 addendum's ADR-0003-C51):
archiving a customer cancels exactly its visits that are Planned at the archive instant, a visit
under way included, writes the Cancelled fact only, and leaves Held and earlier-Cancelled visits
as they were.

The cut-off is judged against the injected clock: one archive runs at an instant long before any
run date and one long after it, so a visit is future to the fixed clock and past to the wall clock,
and the reverse. Visits are planted with their stored flags, since a past visit cannot be planned;
the customers are created and archived through the API. Runtime, on real PostgreSQL and the OIDC
stub; every value is synthetic.
"""

from datetime import UTC, datetime, timedelta

import pytest

from tests.runtime.eko201.conftest import Browser, FakeClock
from tests.runtime.eko301.conftest import MANAGER, REP_A, REP_AND_MANAGER, REP_B, Crm
from tests.runtime.eko305.conftest import archive, read_json
from tests.runtime.eko401.conftest import all_visits, customer, items, period
from tests.runtime.eko406.conftest import (
    plant_visit,
    raw_visit,
    stored_flags,
    visit_but_cancelled,
    visit_state,
)

pytestmark = pytest.mark.runtime

# 10:00 Warsaw (CET) on 2026-12-10.
NOW = datetime(2026, 12, 10, 9, 0, tzinfo=UTC)
DAY = "2026-12-10"
NEXT_DAY = "2026-12-11"
# 2026-12-11 00:00 Warsaw.
WARSAW_MIDNIGHT = datetime(2026, 12, 10, 23, 0, tzinfo=UTC)
HOUR = timedelta(hours=1)
MICROSECOND = timedelta(microseconds=1)
# Long before and long after any run date: the wall clock is between them whenever this runs.
LONG_AGO = datetime(2001, 3, 14, 9, 0, tzinfo=UTC)
LONG_AFTER = datetime(2201, 3, 14, 9, 0, tzinfo=UTC)


class Visits:
    """One customer's visits of K-01: (a) two later ones, the first Moved; (b) one under way;
    (c) one ending exactly at the instant; (d) a Held one; (e) one cancelled earlier and Moved;
    and the edges: one ending a microsecond after the instant, a twin of (a)'s second, one starting
    at Warsaw midnight, and one under way across midnight."""

    def __init__(self, crm: Crm, owner: str, customer_id: str, now: datetime = NOW) -> None:
        def plant(
            start: datetime, end: datetime, *, moved: bool = False, cancelled: bool = False
        ) -> str:
            return plant_visit(
                crm.pg, owner, customer_id, start, end, moved=moved, cancelled=cancelled
            )

        self.later_moved = plant(now + 2 * HOUR, now + 3 * HOUR, moved=True)
        self.next_day = plant(now + 24 * HOUR, now + 25 * HOUR)
        self.under_way = plant(now - HOUR / 2, now + HOUR / 2)
        self.ends_now = plant(now - HOUR, now)
        self.held = plant(now - 24 * HOUR, now - 23 * HOUR)
        self.cancelled_before = plant(now + 4 * HOUR, now + 5 * HOUR, moved=True, cancelled=True)
        self.ends_just_after = plant(now - HOUR, now + MICROSECOND)
        self.twin = plant(now + 24 * HOUR, now + 25 * HOUR)
        self.at_midnight = plant(WARSAW_MIDNIGHT, WARSAW_MIDNIGHT + HOUR)
        self.across_midnight = plant(now - HOUR, WARSAW_MIDNIGHT + 2 * HOUR)

    @property
    def future(self) -> list[str]:
        return [
            self.later_moved,
            self.next_day,
            self.under_way,
            self.ends_just_after,
            self.twin,
            self.at_midnight,
            self.across_midnight,
        ]

    @property
    def untouched(self) -> list[str]:
        return [self.ends_now, self.held, self.cancelled_before]


class Scene:
    def __init__(self, crm: Crm) -> None:
        self.crm = crm
        self.clock = FakeClock(NOW)
        crm.app.state.clock = self.clock
        self.rep_a: Browser = crm.login(REP_A, ["rep"])
        self.manager: Browser = crm.login(MANAGER, ["manager"])
        self.both: Browser = crm.login(REP_AND_MANAGER, ["rep", "manager"])

    def customer_with_visits(self, browser: Browser, owner: str, name: str) -> tuple[str, Visits]:
        customer_id = customer(browser, name)
        return customer_id, Visits(self.crm, owner, customer_id)


@pytest.fixture
def scene(crm: Crm) -> Scene:
    return Scene(crm)


def assert_archive_cancelled_exactly_the_future(
    scene: Scene, archiver: Browser, reader: Browser, customer_id: str, visits: Visits
) -> None:
    pg = scene.crm.pg
    kept = {v: visit_but_cancelled(pg, v) for v in visits.future}
    flags = {v: stored_flags(pg, v) for v in visits.future}
    untouched = {v: raw_visit(pg, v) for v in visits.untouched}
    assert {v: visit_state(reader, v) for v in visits.future} == dict.fromkeys(
        visits.future, "planned"
    )

    answered = archive(archiver, customer_id)
    assert answered.status_code == 200, answered.text[:300]
    assert answered.json()["archived"] is True

    assert {v: visit_state(reader, v) for v in visits.future} == dict.fromkeys(
        visits.future, "cancelled"
    )
    listed = {item["id"]: item["state"] for item in items(all_visits(reader))}
    assert {v: listed[v] for v in visits.future} == dict.fromkeys(visits.future, "cancelled")
    in_day = {item["id"]: item["state"] for item in items(period(reader, DAY, NEXT_DAY))}
    assert {v: in_day[v] for v in visits.future} == dict.fromkeys(visits.future, "cancelled")
    # The Cancelled fact only: Moved as before, every other column byte-equal, the same rows.
    assert {v: stored_flags(pg, v) for v in visits.future} == {
        v: (moved, True) for v, (moved, _) in flags.items()
    }
    assert stored_flags(pg, visits.later_moved) == (True, True)
    assert stored_flags(pg, visits.next_day) == (False, True)
    assert {v: visit_but_cancelled(pg, v) for v in visits.future} == kept
    assert {v: raw_visit(pg, v) for v in visits.untouched} == untouched
    assert visit_state(reader, visits.ends_now) == "held"
    assert visit_state(reader, visits.held) == "held"
    assert visit_state(reader, visits.cancelled_before) == "cancelled"


def test_k01_a_reps_archive_cancels_exactly_its_customers_planned_visits(scene: Scene) -> None:
    customer_id, visits = scene.customer_with_visits(scene.rep_a, REP_A, "Gospodarstwo K01 406")
    assert_archive_cancelled_exactly_the_future(
        scene, scene.rep_a, scene.rep_a, customer_id, visits
    )


def test_k01_a_manager_only_archive_cancels_a_reps_visits_the_same_way(scene: Scene) -> None:
    customer_id, visits = scene.customer_with_visits(scene.rep_a, REP_A, "Gospodarstwo K01 Y")
    assert_archive_cancelled_exactly_the_future(
        scene, scene.manager, scene.rep_a, customer_id, visits
    )


def test_k01_a_rep_and_manager_archive_of_its_own_customer_cancels_the_same_way(
    scene: Scene,
) -> None:
    customer_id, visits = scene.customer_with_visits(
        scene.both, REP_AND_MANAGER, "Gospodarstwo K01 RM"
    )
    assert_archive_cancelled_exactly_the_future(scene, scene.both, scene.both, customer_id, visits)


def test_k01_contrast_the_same_visits_on_a_customer_not_archived_stay_planned(
    scene: Scene,
) -> None:
    archived_id, archived = scene.customer_with_visits(scene.rep_a, REP_A, "Gospodarstwo K01 X")
    _, kept = scene.customer_with_visits(scene.rep_a, REP_A, "Gospodarstwo K01 Z")
    before = {v: raw_visit(scene.crm.pg, v) for v in kept.future + kept.untouched}
    assert archive(scene.rep_a, archived_id).status_code == 200
    assert visit_state(scene.rep_a, archived.later_moved) == "cancelled"
    assert visit_state(scene.rep_a, kept.later_moved) == "planned"
    assert {v: raw_visit(scene.crm.pg, v) for v in before} == before


def test_k01_contrast_ending_at_the_instant_is_kept_one_microsecond_later_is_cancelled(
    scene: Scene,
) -> None:
    customer_id, visits = scene.customer_with_visits(scene.rep_a, REP_A, "Gospodarstwo K01 C")
    assert archive(scene.rep_a, customer_id).status_code == 200
    assert stored_flags(scene.crm.pg, visits.ends_now) == (False, False)
    assert stored_flags(scene.crm.pg, visits.ends_just_after) == (False, True)


def test_k01_the_cut_off_is_the_injected_clock_in_both_directions(scene: Scene) -> None:
    """At an instant long ago, a visit ending an hour later is future to the clock and past to
    the wall clock; at an instant long after, a visit that ended an hour earlier is past to the
    clock and future to the wall clock. A cut-off from the database or process clock flips both."""
    pg = scene.crm.pg
    early = customer(scene.rep_a, "Gospodarstwo K01 dawno")
    late = customer(scene.rep_a, "Gospodarstwo K01 kiedyś")
    future_to_clock = plant_visit(pg, REP_A, early, LONG_AGO - HOUR, LONG_AGO + HOUR)
    past_to_clock = plant_visit(pg, REP_A, late, LONG_AFTER - 2 * HOUR, LONG_AFTER - HOUR)
    wall = datetime.now(UTC)
    assert LONG_AGO + HOUR < wall < LONG_AFTER - 2 * HOUR
    held_before = raw_visit(pg, past_to_clock)

    scene.clock.at = LONG_AGO
    assert archive(scene.rep_a, early).status_code == 200
    scene.clock.at = LONG_AFTER
    assert archive(scene.rep_a, late).status_code == 200

    assert stored_flags(pg, future_to_clock) == (False, True)
    assert raw_visit(pg, past_to_clock) == held_before


def test_k01_a_visit_another_subject_owns_on_the_archived_customer_is_cancelled(
    scene: Scene,
) -> None:
    """Q-C A: every visit of the archived customer, whoever owns it (reachable only after
    reassignment, so planted)."""
    customer_id = customer(scene.rep_a, "Gospodarstwo K01 dryf")
    drifted = plant_visit(scene.crm.pg, REP_B, customer_id, NOW + HOUR, NOW + 2 * HOUR)
    kept = visit_but_cancelled(scene.crm.pg, drifted)
    assert archive(scene.rep_a, customer_id).status_code == 200
    assert stored_flags(scene.crm.pg, drifted) == (False, True)
    assert visit_but_cancelled(scene.crm.pg, drifted) == kept


def test_k01_edge_a_customer_with_no_visits_archives_as_before(scene: Scene) -> None:
    customer_id = customer(scene.rep_a, "Gospodarstwo K01 pusty")
    answered = archive(scene.rep_a, customer_id)
    assert answered.status_code == 200, answered.text[:300]
    assert answered.json() == read_json(scene.rep_a, customer_id)
    assert answered.json()["archived"] is True
