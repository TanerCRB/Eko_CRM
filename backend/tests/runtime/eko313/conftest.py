"""EKO-3-13 carriers: EKO-3-07's (the shipped `create_app()` on real PostgreSQL 18 and the local
OIDC stub, a real session per synthetic staff member, the application's clock the test's), bound
here by name, the scene every criterion starts from, and the two pause points of a reassignment.

A reassignment is held on an advisory lock the test owns by a test-only trigger, at one of two
points (ADR-0003-C54's control): `AFTER_WRITES`, a `BEFORE INSERT` trigger on the event records,
holds it after it has locked and written the customer, its visits and its actions and before its
first event-record insert (the EKO-3-07 R-01 pattern); `BEFORE_ACTIONS`, a `BEFORE UPDATE` trigger
on `visit`, holds it after it has locked the customer and before its action statement. A write is
started only once the reassignment waits there, and the reassignment is released once the write
waits on a row lock or has already answered: a write that never waits fails on the final state, not
on a timeout. Every value is synthetic (ADR-0005).
"""

import time
from collections.abc import Callable, Iterator
from concurrent.futures import Future, ThreadPoolExecutor
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import timedelta
from typing import Any

import httpx
import pytest

from tests.runtime.eko201.conftest import Browser, FakeClock
from tests.runtime.eko301.conftest import MANAGER, REP_A, REP_B, Crm
from tests.runtime.eko307 import conftest as eko307
from tests.runtime.eko307.conftest import (
    NOW,
    marks,
    plant_customer,
    plant_visit,
    queued,
    reassign,
)
from tests.runtime.eko401 import (
    test_eko401_k07_writes_only_the_visit_no_call_no_value_in_logs as eko401_k07,
)
from tests.runtime.eko401.test_eko401_k07_writes_only_the_visit_no_call_no_value_in_logs import (
    Outbound,
)
from tests.runtime.eko403.conftest import plant_note
from tests.runtime.eko404.conftest import (
    CANCELLED,
    DONE,
    IN_PROGRESS,
    TO_DO,
    change_rows,
    plant_action,
    raw_action,
)
from tests.support.pg_instance import Postgres

pg = eko307.pg
clean = eko307.clean
stub = eko307.stub
clock = eko307.clock
make_app = eko307.make_app
browser_for = eko307.browser_for
clean_customers = eko307.clean_customers
crm = eko307.crm
# The socket recorder of the C52 test (EKO-3-07 K-03), for K-07.
outbound = eko401_k07.outbound

WAIT_SECONDS = 30
ROW_LOCK_WAITS = ("transactionid", "tuple")
# Every pairing the K-01 race runs: the stored closed status and the requested open one.
REOPENS = [(DONE, TO_DO), (DONE, IN_PROGRESS), (CANCELLED, TO_DO), (CANCELLED, IN_PROGRESS)]
REOPEN_IDS = [f"{source}-to-{target}" for source, target in REOPENS]
EDIT = {"description": "Opis po zmianie EKO-3-13", "due_date": "2026-12-01"}


@dataclass(frozen=True)
class Pause:
    """Where a reassignment is held: the trigger's table and event, and its own advisory key."""

    name: str
    table: str
    event: str
    key: int


AFTER_WRITES = Pause("eko313_after_writes", "calendar_event", "INSERT", 313_313)
BEFORE_ACTIONS = Pause("eko313_before_actions", "visit", "UPDATE", 313_314)


class Scene:
    """Rep A's customers X and Y, each with a future visit of A's and a note of A's; on X a Done
    action D, a Cancelled action E and a To do action O, each owned and authored by A, D and E
    with a due date; on Y a Done action G of A's. A, B and the manager logged in."""

    def __init__(self, crm: Crm, clock: FakeClock) -> None:
        assert clock.at == NOW
        self.crm = crm
        self.pg: Postgres = crm.pg
        self.rep_a: Browser = crm.login(REP_A, ["rep"])
        self.rep_b: Browser = crm.login(REP_B, ["rep"])
        self.manager: Browser = crm.login(MANAGER, ["manager"])
        starts = NOW + timedelta(days=2)
        ends = starts + timedelta(hours=1)
        self.x = plant_customer(self.pg, REP_A, "Gospodarstwo K313 X")
        self.y = plant_customer(self.pg, REP_A, "Gospodarstwo K313 Y")
        self.fx = plant_visit(self.pg, REP_A, self.x, starts, ends)
        self.fy = plant_visit(self.pg, REP_A, self.y, starts, ends)
        self.nx = plant_note(self.pg, REP_A, self.x, "Notatka K313 X")
        self.ny = plant_note(self.pg, REP_A, self.y, "Notatka K313 Y")
        due = "2026-11-20"
        self.actions = {
            DONE: plant_action(self.pg, self.nx, REP_A, REP_A, status=DONE, due_date=due),
            CANCELLED: plant_action(self.pg, self.nx, REP_A, REP_A, status=CANCELLED, due_date=due),
            TO_DO: plant_action(self.pg, self.nx, REP_A, REP_A, status=TO_DO, due_date=due),
        }
        self.d, self.e, self.o = (self.actions[s] for s in (DONE, CANCELLED, TO_DO))
        self.g = plant_action(self.pg, self.ny, REP_A, REP_A, status=DONE, due_date=due)


@pytest.fixture
def scene(crm: Crm, clock: FakeClock) -> Scene:
    return Scene(crm, clock)


def _waiting(pg: Postgres, events: tuple[str, ...]) -> bool:
    [(count,)] = pg.rows(
        "SELECT count(*) FROM pg_stat_activity WHERE usename = 'eko_app' "
        "AND wait_event_type = 'Lock' AND wait_event = ANY(%s)",
        (list(events),),
    )
    return bool(count)


def held(pg: Postgres) -> None:
    """Until the reassignment waits on the test's advisory lock."""
    deadline = time.monotonic() + WAIT_SECONDS
    while time.monotonic() < deadline:
        if _waiting(pg, ("advisory",)):
            return
        time.sleep(0.05)
    raise AssertionError("the reassignment never reached its pause point")


def row_lock_wait_or_answer(pg: Postgres, write: "Future[Any]") -> bool:
    """Until an application backend waits on a row lock, or the write has answered, or the bound
    passes; whether a row-lock wait was seen. The caller asserts on the state either way."""
    deadline = time.monotonic() + WAIT_SECONDS
    while time.monotonic() < deadline:
        if _waiting(pg, ROW_LOCK_WAITS):
            return True
        if write.done():
            return False
        time.sleep(0.05)
    return False


@contextmanager
def paused(pg: Postgres, pause: Pause) -> Iterator[Callable[[], None]]:
    """A reassignment held at `pause` until the yielded release."""
    holder = pg.connect()
    holder.execute("SELECT pg_advisory_lock(%s)", (pause.key,))
    with pg.connect() as connection:
        connection.execute(
            f"CREATE FUNCTION {pause.name}() RETURNS trigger LANGUAGE plpgsql AS $$ "
            f"BEGIN PERFORM pg_advisory_lock_shared({pause.key}); "
            f"PERFORM pg_advisory_unlock_shared({pause.key}); RETURN NEW; END $$"
        )
        connection.execute(
            f"CREATE TRIGGER {pause.name} BEFORE {pause.event} ON {pause.table} "
            f"FOR EACH ROW EXECUTE FUNCTION {pause.name}()"
        )
    released = False

    def release() -> None:
        nonlocal released
        if not released:
            holder.execute("SELECT pg_advisory_unlock(%s)", (pause.key,))
            released = True

    try:
        yield release
    finally:
        release()
        holder.close()
        with pg.connect() as connection:
            connection.execute(f"DROP TRIGGER IF EXISTS {pause.name} ON {pause.table}")
            connection.execute(f"DROP FUNCTION IF EXISTS {pause.name}()")


@dataclass(frozen=True)
class Raced:
    reassigned: httpx.Response
    written: httpx.Response
    lock_wait_seen: bool


def race(
    scene: Scene, pause: Pause, customers: list[str], write: Callable[[], httpx.Response]
) -> Raced:
    """The manager's reassignment of `customers` to B held at `pause`, `write` started against
    it, then the reassignment released once the write waits on a row lock or has answered."""
    with paused(scene.pg, pause) as release, ThreadPoolExecutor(max_workers=2) as pool:
        reassigned = pool.submit(reassign, scene.manager, customers, REP_B)
        held(scene.pg)
        written = pool.submit(write)
        try:
            seen = row_lock_wait_or_answer(scene.pg, written)
        finally:
            release()
        return Raced(
            reassigned.result(timeout=WAIT_SECONDS), written.result(timeout=WAIT_SECONDS), seen
        )


def unblocked(
    scene: Scene, pause: Pause, customers: list[str], write: Callable[[], httpx.Response]
) -> tuple[httpx.Response, httpx.Response]:
    """The contrast: `write` answered while the reassignment of `customers` is still held at
    `pause`, so it did not wait for it; then the reassignment released. Both answers."""
    with paused(scene.pg, pause) as release, ThreadPoolExecutor(max_workers=2) as pool:
        reassigned = pool.submit(reassign, scene.manager, customers, REP_B)
        held(scene.pg)
        try:
            written = pool.submit(write).result(timeout=WAIT_SECONDS)
            assert not reassigned.done(), "the reassignment was not held during the write"
        finally:
            release()
        return reassigned.result(timeout=WAIT_SECONDS), written


def recorded(pg: Postgres, action_id: str) -> tuple[str, list[str]]:
    """An action's row and its history rows, every column as text."""
    return raw_action(pg, action_id), change_rows(pg, action_id)


def open_owned_by(pg: Postgres, customer_id: str, owner: str) -> list[str]:
    """The actions of a customer in To do or In progress owned by `owner`."""
    return [
        identifier
        for (identifier,) in pg.rows(
            "SELECT id::text FROM action WHERE customer_id = %s AND owner_subject = %s "
            "AND status = ANY(%s)",
            (customer_id, owner, [TO_DO, IN_PROGRESS]),
        )
    ]


def nothing_sent_but_the_moves(scene: Scene, recorder: Outbound, moved_visits: set[str]) -> None:
    """K-07: no outbound connection since the recorder was cleared, and exactly one create is queued
    per visit the reassignment moved, for its new owner and at the instant (EKO-5-06); none added by
    a status change or an edit, and no mark. The creates being there is the contrast that the
    observation is not blind."""
    assert recorder.addresses == []
    assert moved_visits, "a scene whose reassignment moves no visit would observe nothing"
    assert marks(scene.pg) == {}
    assert queued(scene.pg) == {visit: (REP_B, NOW) for visit in moved_visits}
