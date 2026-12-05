"""EKO-3-07, Reviewer finding R-01 (the addendum's sections 2 and 3: every future visit of a
reassigned customer moves, and a rep writes only on its own customer): a rep's visit create, note
on the customer or note on a future visit, racing a reassignment of that customer away from it,
is judged on the customer's owner after the reassignment commits. It is refused as for a customer
the rep cannot see, and nothing is stored; no visit stays behind with the previous owner.

The race is made deterministic on the real reassignment: a test-only trigger on the transfer
storage makes the reassignment wait on an advisory lock the test holds, after it has locked and
written the customer, its visits and its actions and before its mark insert. The create is started
only once the reassignment waits there, and the reassignment is released only once the create
waits on a row lock. With the customer row read without a lock the create passes on the previous
owner and stores its row; the creates lock that row (`FOR KEY SHARE`), which the reassignment's
`FOR UPDATE` conflicts with, so they wait and are judged again. The visit-create case also fails
when the reassignment's own `FOR UPDATE` is removed: its `UPDATE` then takes a lock `FOR KEY SHARE`
does not wait on, and the create never blocks. Runtime, on real PostgreSQL and the OIDC stub; every
value is synthetic.
"""

import time
from collections.abc import Callable, Iterator
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from datetime import timedelta

import httpx
import pytest
from psycopg import sql

from tests.runtime.eko201.conftest import Browser, FakeClock
from tests.runtime.eko301.conftest import MANAGER, REP_A, REP_B, Crm
from tests.runtime.eko307.conftest import (
    NOT_FOUND,
    NOW,
    moved,
    owners,
    plant_customer,
    plant_visit,
    reassign,
    status_and_json,
)
from tests.runtime.eko401.conftest import plan, visit_body
from tests.runtime.eko403.conftest import add_to_customer, add_to_visit, plant_note
from tests.runtime.eko404.conftest import body, create
from tests.support.pg_instance import Postgres

pytestmark = pytest.mark.runtime

GATE_KEY = 307_307
WAIT_SECONDS = 30
# A Warsaw day well after the injected instant, so the planned visit is a future one.
DAY = "2026-11-20"
ROW_LOCK_WAITS = ("transactionid", "tuple")


class Scene:
    """Rep A's customer X with a future visit F of A's, a note of A's and a manager's note on X;
    A, B and the manager logged in."""

    def __init__(self, crm: Crm, clock: FakeClock) -> None:
        assert clock.at == NOW
        self.crm = crm
        self.rep_a: Browser = crm.login(REP_A, ["rep"])
        crm.login(REP_B, ["rep"])
        self.manager: Browser = crm.login(MANAGER, ["manager"])
        self.x = plant_customer(crm.pg, REP_A, "Gospodarstwo R01")
        starts = NOW + timedelta(days=2)
        self.f = plant_visit(crm.pg, REP_A, self.x, starts, starts + timedelta(hours=1))
        self.note_a = plant_note(crm.pg, REP_A, self.x, "Notatka A R01")
        self.note_m = plant_note(crm.pg, MANAGER, self.x, "Notatka kierownika R01", by_manager=True)

    def creates(self) -> dict[str, Callable[[], httpx.Response]]:
        return {
            "visit": lambda: plan(self.rep_a, visit_body(self.x, (DAY, "10:00"), (DAY, "11:00"))),
            "note on the customer": lambda: add_to_customer(
                self.rep_a, self.x, {"text": "Notatka R01"}
            ),
            "note on a future visit": lambda: add_to_visit(
                self.rep_a, self.f, {"text": "Notatka R01 na wizycie"}
            ),
            # R-02: an action from the rep's own note on X.
            "action by the rep": lambda: create(self.rep_a, body(self.note_a, "Akcja A R01")),
            # R-02: an action from the manager's note on X; its owner is the customer's owner.
            "action by the manager": lambda: create(
                self.manager, body(self.note_m, "Akcja kierownika R01")
            ),
        }


@pytest.fixture
def scene(crm: Crm, clock: FakeClock) -> Scene:
    return Scene(crm, clock)


def waiting(pg: Postgres, events: tuple[str, ...]) -> None:
    """Until an application backend waits on a lock of one of `events`."""
    deadline = time.monotonic() + WAIT_SECONDS
    while time.monotonic() < deadline:
        [(count,)] = pg.rows(
            "SELECT count(*) FROM pg_stat_activity WHERE usename = 'eko_app' "
            "AND wait_event_type = 'Lock' AND wait_event = ANY(%s)",
            (list(events),),
        )
        if count:
            return
        time.sleep(0.05)
    raise AssertionError(f"no application backend waited on {events}")


@contextmanager
def gate(pg: Postgres) -> Iterator[Callable[[], None]]:
    """The reassignment's mark insert held on an advisory lock until the yielded release."""
    holder = pg.connect()
    holder.execute("SELECT pg_advisory_lock(%s)", (GATE_KEY,))
    with pg.connect() as connection:
        connection.execute(
            "CREATE FUNCTION eko307_r01_gate() RETURNS trigger LANGUAGE plpgsql AS $$ "
            f"BEGIN PERFORM pg_advisory_lock_shared({GATE_KEY}); "
            f"PERFORM pg_advisory_unlock_shared({GATE_KEY}); RETURN NEW; END $$"
        )
        connection.execute(
            "CREATE TRIGGER eko307_r01_gate BEFORE INSERT ON visit_calendar_transfer "
            "FOR EACH ROW EXECUTE FUNCTION eko307_r01_gate()"
        )
    released = False

    def release() -> None:
        nonlocal released
        if not released:
            holder.execute("SELECT pg_advisory_unlock(%s)", (GATE_KEY,))
            released = True

    try:
        yield release
    finally:
        release()
        holder.close()
        with pg.connect() as connection:
            connection.execute("DROP TRIGGER IF EXISTS eko307_r01_gate ON visit_calendar_transfer")
            connection.execute("DROP FUNCTION IF EXISTS eko307_r01_gate()")


def ids(pg: Postgres, table: str) -> set[str]:
    query = sql.SQL("SELECT id::text FROM {}").format(sql.Identifier(table))
    with pg.connect() as connection:
        return {identifier for (identifier,) in connection.execute(query).fetchall()}


def race(scene: Scene, create: Callable[[], httpx.Response]) -> tuple[httpx.Response, ...]:
    """The reassignment of X to B held open after its writes, the create started against it, then
    the reassignment released; both answers."""
    pg = scene.crm.pg
    with gate(pg) as release, ThreadPoolExecutor(max_workers=2) as pool:
        reassigned = pool.submit(reassign, scene.manager, [scene.x], REP_B)
        waiting(pg, ("advisory",))
        created = pool.submit(create)
        try:
            waiting(pg, ROW_LOCK_WAITS)
        finally:
            release()
        return reassigned.result(timeout=WAIT_SECONDS), created.result(timeout=WAIT_SECONDS)


REFUSED_KINDS = ["visit", "note on the customer", "note on a future visit", "action by the rep"]


@pytest.mark.parametrize("kind", REFUSED_KINDS)
def test_r01_a_create_racing_a_reassignment_is_refused_and_stores_nothing(
    scene: Scene, kind: str
) -> None:
    pg = scene.crm.pg
    before = {table: ids(pg, table) for table in ("visit", "note", "action")}
    reassigned, created = race(scene, scene.creates()[kind])
    moved(reassigned)
    assert created.status_code == NOT_FOUND[0], created.text[:300]
    assert status_and_json(created) == NOT_FOUND, created.text[:300]
    assert {table: ids(pg, table) for table in before} == before
    assert owners(pg, "customer")[scene.x] == REP_B
    assert set(owners(pg, "visit").values()) == {REP_B}


def test_r02_a_managers_action_racing_a_reassignment_is_owned_by_the_new_owner(
    scene: Scene,
) -> None:
    """R-02 (ADR-0003-C47, the addendum's section 2): a manager's action is owned by the note's
    customer's owner, judged on the committed customer, so the race leaves no open action with
    the previous owner. The create is answered 201 as without the race."""
    pg = scene.crm.pg
    before = ids(pg, "action")
    reassigned, created = race(scene, scene.creates()["action by the manager"])
    moved(reassigned)
    assert created.status_code == 201, created.text[:300]
    [added] = ids(pg, "action") - before
    assert added == created.json()["id"]
    assert owners(pg, "action")[added] == REP_B
    assert REP_A not in owners(pg, "action").values()


@pytest.mark.parametrize("kind", [*REFUSED_KINDS, "action by the manager"])
def test_r01_contrast_without_a_reassignment_the_same_create_is_stored(
    scene: Scene, kind: str
) -> None:
    created = scene.creates()[kind]()
    assert created.status_code == 201, created.text[:300]
