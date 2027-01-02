"""EKO-3-07 K-02 (CUS-10, PRH-5, PRH-6, VIS-9, VIS-10; G-1 A, G-2 A, G-3 A, C-1 A; the accepted
draft's section 2, ADR-0003-C52): the named customers, each of their future visits and each of
their open actions move to the target; no other column, no history row and no other customer
changes.

A visit's changes follow its own owner, so a moved visit is observed through the new owner's
change of it (ADR-0003-C44). An action's visibility follows its customer's owner (C47), so no read
can tell an action moved; the action half is observed through the owner-only transition of C48.
Selection is by customer, never by previous owner: rep C's future visit on X moves, and rep A's
other customer W, which differs from X only in case, stays. The clock is the test's, fixed. Runtime,
on real PostgreSQL and the OIDC stub; every value is synthetic.
"""

from datetime import UTC, datetime

import pytest

from tests.runtime.eko201.conftest import Browser, FakeClock
from tests.runtime.eko301.conftest import MANAGER, REP_A, REP_B, Crm
from tests.runtime.eko305.conftest import archive
from tests.runtime.eko307.conftest import (
    NOW,
    REP_C,
    Holdings,
    moved,
    owners,
    plant_customer,
    plant_holdings,
    plant_visit,
    queued,
    reassign,
    snapshot,
    without_owner,
)
from tests.runtime.eko401.conftest import read_visit
from tests.runtime.eko402.conftest import change_body, edit
from tests.runtime.eko403.conftest import plant_note
from tests.runtime.eko404.conftest import IN_PROGRESS, TO_DO, change, plant_action, read

pytestmark = pytest.mark.runtime

OWNER_TABLES = ("customer", "visit", "action")
UNTOUCHED_TABLES = ("customer_contact", "note", "action_status_change", "staff_display_name")


class Scene:
    """Rep A's X, Y and W (W named as X but for case), rep B's V and rep C's U, each holding the
    visits of `visit_times`, notes and actions in every status; A, B, C and the manager logged
    in."""

    def __init__(self, crm: Crm, clock: FakeClock) -> None:
        self.crm, self.now = crm, clock.at
        assert self.now == NOW
        self.rep_a: Browser = crm.login(REP_A, ["rep"])
        self.rep_b: Browser = crm.login(REP_B, ["rep"])
        self.rep_c: Browser = crm.login(REP_C, ["rep"])
        self.manager: Browser = crm.login(MANAGER, ["manager"])
        pg = crm.pg
        self.x = plant_holdings(pg, REP_A, "Gospodarstwo Iksińskich", self.now)
        self.y = plant_holdings(pg, REP_A, "Gospodarstwo Igrekowe", self.now)
        self.w = plant_holdings(pg, REP_A, "GOSPODARSTWO IKSIŃSKICH", self.now, town="ŻNIN")
        self.v = plant_holdings(pg, REP_B, "Gospodarstwo Wu", self.now)
        self.u = plant_holdings(pg, REP_C, "Gospodarstwo U", self.now)

    @property
    def everyone(self) -> list[Holdings]:
        return [self.x, self.y, self.w, self.v, self.u]


@pytest.fixture
def scene(crm: Crm, clock: FakeClock) -> Scene:
    return Scene(crm, clock)


class Before:
    """Owners, rows without the owner, and every other table, as they were."""

    def __init__(self, crm: Crm) -> None:
        self.owners = {table: owners(crm.pg, table) for table in OWNER_TABLES}
        self.rows = {table: without_owner(crm.pg, table) for table in OWNER_TABLES}
        self.tables = snapshot(crm.pg)


def expected_owners(
    before: Before, moved_to: str, holdings: list[Holdings]
) -> dict[str, dict[str, str]]:
    """The owners after `holdings` move to `moved_to`: each customer, its future visits and its
    open actions; every other record keeps its owner."""
    expected = {table: dict(found) for table, found in before.owners.items()}
    for held in holdings:
        expected["customer"][held.customer] = moved_to
        for visit_id in held.future:
            expected["visit"][visit_id] = moved_to
        for action_id in held.open:
            expected["action"][action_id] = moved_to
    return expected


def assert_moved(crm: Crm, before: Before, moved_to: str, holdings: list[Holdings]) -> None:
    after = {table: owners(crm.pg, table) for table in OWNER_TABLES}
    assert after == expected_owners(before, moved_to, holdings)
    for table in OWNER_TABLES:
        assert without_owner(crm.pg, table) == before.rows[table], table
    tables = snapshot(crm.pg)
    for table in UNTOUCHED_TABLES:
        assert tables[table] == before.tables[table], table


def test_k02_one_customer_moves_with_its_future_visits_and_open_actions(scene: Scene) -> None:
    before = Before(scene.crm)
    moved(reassign(scene.manager, [scene.x.customer], REP_B))
    assert_moved(scene.crm, before, REP_B, [scene.x])


@pytest.mark.parametrize("order", ["forward", "reverse"])
def test_k02_a_bulk_request_moves_each_customer_the_same_way(scene: Scene, order: str) -> None:
    before = Before(scene.crm)
    named = [scene.x.customer, scene.y.customer]
    moved(reassign(scene.manager, named if order == "forward" else named[::-1], REP_B))
    assert_moved(scene.crm, before, REP_B, [scene.x, scene.y])


def test_k02_the_new_owner_changes_a_moved_visit_and_moves_a_moved_action(scene: Scene) -> None:
    moved(reassign(scene.manager, [scene.x.customer], REP_B))
    # "later" starts a day after the instant, 2026-11-13 09:00 in Warsaw; moved by an hour.
    later = scene.x.visits["later"]
    changed = edit(
        scene.rep_b, later, change_body(("2026-11-13", "10:00"), ("2026-11-13", "11:00"))
    )
    assert changed.status_code == 200, changed.text[:300]
    for kind in ("to_do", "manager_to_do"):
        transition = change(scene.rep_b, scene.x.actions[kind], IN_PROGRESS)
        assert transition.status_code == 200, (kind, transition.text[:300])
    back = change(scene.rep_b, scene.x.actions["in_progress"], TO_DO)
    assert back.status_code == 200, back.text[:300]


def test_k02_contrast_what_is_not_future_or_open_stays_with_the_old_owner(scene: Scene) -> None:
    before = Before(scene.crm)
    moved(reassign(scene.manager, [scene.x.customer], REP_B))
    for visit_id in scene.x.past:
        assert owners(scene.crm.pg, "visit")[visit_id] == before.owners["visit"][visit_id]
        assert read_visit(scene.rep_a, visit_id).status_code == 200
    for action_id in scene.x.closed:
        assert owners(scene.crm.pg, "action")[action_id] == REP_A
        shown = read(scene.rep_b, action_id)
        assert shown.status_code == 200
        assert shown.json()["owned_by_caller"] is False
    # The manager-created action keeps its author and its mark.
    manager_made = read(scene.rep_b, scene.x.actions["manager_to_do"]).json()
    assert manager_made["by_manager"] is True
    assert manager_made["owned_by_caller"] is True
    assert manager_made["authored_by_caller"] is False


def test_k02_contrast_naming_w_moves_w(scene: Scene) -> None:
    before = Before(scene.crm)
    moved(reassign(scene.manager, [scene.w.customer], REP_B))
    assert_moved(scene.crm, before, REP_B, [scene.w])


def test_k02_edge_a_bare_customer_moves_alone_and_one_with_one_of_each_moves_both(
    scene: Scene,
) -> None:
    pg = scene.crm.pg
    bare = plant_customer(pg, REP_A, "Gospodarstwo Puste", contact=None)
    single = plant_customer(pg, REP_A, "Gospodarstwo Pojedyncze", contact=None)
    hour = datetime(2026, 11, 20, 9, 0, tzinfo=UTC)
    visit = plant_visit(pg, REP_A, single, hour, hour.replace(hour=10))
    note = plant_note(pg, REP_A, single, "Notatka pojedyncza")
    action = plant_action(pg, note, REP_A, REP_A, status=TO_DO)
    before = Before(scene.crm)
    moved(reassign(scene.manager, [bare, single], REP_B))
    expected = expected_owners(before, REP_B, [])
    expected["customer"] |= {bare: REP_B, single: REP_B}
    expected["visit"][visit] = REP_B
    expected["action"][action] = REP_B
    assert {table: owners(pg, table) for table in OWNER_TABLES} == expected


def test_k02_edge_a_bulk_of_exactly_500_customers_succeeds(scene: Scene) -> None:
    pg = scene.crm.pg
    named = [
        identifier
        for (identifier,) in pg.rows(
            "INSERT INTO customer (id, name, country, owner_subject) "
            "SELECT gen_random_uuid(), 'Gospodarstwo nr ' || n, 'PL', %s "
            "FROM generate_series(1, 500) AS n RETURNING id::text",
            (REP_A,),
        )
    ]
    assert len(named) == 500
    moved(reassign(scene.manager, named, REP_B))
    after = owners(pg, "customer")
    assert {after[identifier] for identifier in named} == {REP_B}
    assert after[scene.x.customer] == REP_A


def test_k02_edge_an_archived_customer_moves_with_what_it_holds_and_stays_archived(
    scene: Scene,
) -> None:
    archived = plant_holdings(
        scene.crm.pg,
        REP_A,
        "Gospodarstwo Zarchiwizowane",
        scene.now,
        archived_at=datetime(2026, 11, 1, 12, 0, tzinfo=UTC),
    )
    before = Before(scene.crm)
    moved(reassign(scene.manager, [archived.customer], REP_B))
    assert_moved(scene.crm, before, REP_B, [archived])
    [(archived_at,)] = scene.crm.pg.rows(
        "SELECT archived_at FROM customer WHERE id = %s", (archived.customer,)
    )
    assert archived_at == datetime(2026, 11, 1, 12, 0, tzinfo=UTC)


def test_k02_edge_reassigning_to_the_current_owner_changes_nothing(scene: Scene) -> None:
    before = snapshot(scene.crm.pg)
    moved(reassign(scene.manager, [scene.v.customer], REP_B))
    assert snapshot(scene.crm.pg) == before
    assert queued(scene.crm.pg) == {}


def test_k02_edge_a_customer_archived_through_the_endpoint_moves_what_the_archive_left(
    scene: Scene,
) -> None:
    """C-1 A with EKO-4-06 merged first (the EKO-3-07 addendum, "#317 first"): the archive endpoint
    cancels X's future visits and open actions; reassigning X then moves the customer and only a
    future visit and open action that still exist afterwards. What the archive cancelled stays with
    the old owner, byte-equal, with nothing queued for the calendars."""
    pg, x = scene.crm.pg, scene.x
    archived = archive(scene.rep_a, x.customer)
    assert archived.status_code == 200, archived.text[:300]
    assert archived.json()["archived"] is True
    cancelled_by_archive = {
        visit_id for visit_id in x.future if read_visit(scene.manager, visit_id).json()["state"]
        == "cancelled"
    }  # fmt: skip
    assert cancelled_by_archive == x.future
    survivor_start = datetime(2026, 11, 20, 9, 0, tzinfo=UTC)
    survivor = plant_visit(pg, REP_A, x.customer, survivor_start, survivor_start.replace(hour=10))
    open_after = plant_action(pg, x.notes["on_customer"], REP_A, REP_A, status=TO_DO)
    before = Before(scene.crm)
    moved(reassign(scene.manager, [x.customer], REP_B))
    expected = expected_owners(before, REP_B, [])
    expected["customer"][x.customer] = REP_B
    expected["visit"][survivor] = REP_B
    expected["action"][open_after] = REP_B
    assert {table: owners(pg, table) for table in OWNER_TABLES} == expected
    for table in OWNER_TABLES:
        assert without_owner(pg, table) == before.rows[table], table
    assert set(queued(pg)) == {survivor}
    [(still_archived,)] = pg.rows("SELECT archived_at IS NOT NULL FROM customer WHERE id = %s",
                                  (x.customer,))  # fmt: skip
    assert still_archived
