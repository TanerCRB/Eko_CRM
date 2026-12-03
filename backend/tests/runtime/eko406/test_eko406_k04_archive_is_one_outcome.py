"""EKO-4-06 K-04 (gate 1 G-4 A, Q-B A; the EKO-4-06 addendum's ADR-0003-C51): the archived state
and its effects are one outcome. A failure in any part leaves the customer active and every visit,
action and history row as before, and a retry then applies all of it.

The failure is a real PostgreSQL error: a listener on the application's own engine rewrites one
chosen statement of the archive request to name a table that does not exist, so the server refuses
it inside the request's transaction. It is placed in turn on the first and on the second history
insert (the last kind of write), on the visit write, and on the read-back after every write. The
double-submit edge releases a second archive of the same customer just after the first one's
customer update, through the same instrumentation and a thread the first request waits on until
PostgreSQL shows the second blocked on the customer row. Runtime, on real PostgreSQL and the OIDC
stub; every value is synthetic.
"""

import re
import threading
import time
from collections.abc import Callable, Iterator
from datetime import UTC, datetime, timedelta
from typing import Any

import httpx
import pytest
from sqlalchemy import Connection, Engine, event

from tests.runtime.eko201.conftest import Browser, FakeClock
from tests.runtime.eko301.conftest import REP_A, Crm
from tests.runtime.eko305.conftest import archive, read_json
from tests.runtime.eko401.conftest import customer
from tests.runtime.eko404.conftest import (
    CANCELLED,
    DONE,
    IN_PROGRESS,
    TO_DO,
    body,
    change,
    create,
    created_id,
    ok,
    own_note,
)
from tests.runtime.eko406.conftest import (
    archived_at,
    change_rows_of,
    changed_rows,
    owned_rows,
    plant_visit,
    stored_flags,
)
from tests.support.pg_instance import Postgres

pytestmark = pytest.mark.runtime

NOW = datetime(2026, 12, 10, 9, 0, tzinfo=UTC)
LATER = NOW + timedelta(minutes=7)
HOUR = timedelta(hours=1)
UNAVAILABLE = (503, {"detail": "temporarily unavailable"})
HISTORY_INSERT = "INSERT INTO action_status_change "
VISIT_UPDATE = "UPDATE visit SET "
CUSTOMER_UPDATE = "UPDATE customer SET archived_at"
READ_BACK = re.compile(r"\bFROM customer\b")
# Text no answer of a failed archive may carry: the records' own values.
TEXTS = ("Gospodarstwo K04 406", "Notatka K04 406", "Akcja K04")
LOCK_WAIT_SECONDS = 30


class Scene:
    def __init__(self, crm: Crm) -> None:
        self.crm = crm
        self.clock = FakeClock(NOW)
        crm.app.state.clock = self.clock
        self.rep_a: Browser = crm.login(REP_A, ["rep"])
        self.customer = customer(self.rep_a, "Gospodarstwo K04 406")
        pg = crm.pg
        self.future = plant_visit(pg, REP_A, self.customer, NOW + HOUR, NOW + 2 * HOUR)
        self.held = plant_visit(pg, REP_A, self.customer, NOW - 2 * HOUR, NOW - HOUR)
        note = own_note(self.rep_a, self.customer, "Notatka K04 406")
        self.to_do = created_id(create(self.rep_a, body(note, "Akcja K04 a")))
        self.in_progress = created_id(create(self.rep_a, body(note, "Akcja K04 b")))
        ok(change(self.rep_a, self.in_progress, IN_PROGRESS))
        self.done = created_id(create(self.rep_a, body(note, "Akcja K04 c")))
        ok(change(self.rep_a, self.done, DONE))

    def assert_every_effect_once(self) -> None:
        pg = self.crm.pg
        assert archived_at(pg, self.customer) is not None
        assert stored_flags(pg, self.future) == (False, True)
        assert stored_flags(pg, self.held) == (False, False)
        assert [(r["from_status"], r["to_status"]) for r in change_rows_of(pg, self.to_do)] == [
            (TO_DO, CANCELLED)
        ]
        assert [
            (r["from_status"], r["to_status"]) for r in change_rows_of(pg, self.in_progress)
        ] == [(TO_DO, IN_PROGRESS), (IN_PROGRESS, CANCELLED)]
        assert [(r["from_status"], r["to_status"]) for r in change_rows_of(pg, self.done)] == [
            (TO_DO, DONE)
        ]


@pytest.fixture
def scene(crm: Crm) -> Scene:
    return Scene(crm)


class FaultOn:
    """Test instrumentation on the application's own engine: the `nth` statement for which
    `matches` holds, counted once `armed` has seen its statement (or from the start), is
    rewritten so that `pattern` names a table that does not exist; PostgreSQL refuses it."""

    def __init__(
        self,
        engine: Engine,
        matches: Callable[[str], bool],
        pattern: re.Pattern[str],
        replacement: str,
        *,
        nth: int = 1,
        armed: Callable[[str], bool] | None = None,
    ) -> None:
        self.engine = engine
        self.matches = matches
        self.pattern = pattern
        self.replacement = replacement
        self.nth = nth
        self.armed = armed
        self.seen = 0
        self.fired = 0
        event.listen(engine, "before_cursor_execute", self._before, retval=True)

    def _before(
        self, conn: Connection, cursor: Any, statement: str, parameters: Any, *rest: Any
    ) -> tuple[str, Any]:
        if self.armed is not None:
            if self.armed(statement):
                self.armed = None
            return statement, parameters
        if self.fired or not self.matches(statement):
            return statement, parameters
        self.seen += 1
        if self.seen < self.nth:
            return statement, parameters
        self.fired += 1
        return self.pattern.sub(self.replacement, statement, count=1), parameters

    def remove(self) -> None:
        if event.contains(self.engine, "before_cursor_execute", self._before):
            event.remove(self.engine, "before_cursor_execute", self._before)


def starts(prefix: str) -> Callable[[str], bool]:
    return lambda statement: statement.startswith(prefix)


FAULTS = {
    "first-history-insert": lambda engine: FaultOn(
        engine, starts(HISTORY_INSERT), re.compile(r"\baction_status_change\b"), "eko406_fault"
    ),
    "second-history-insert": lambda engine: FaultOn(
        engine,
        starts(HISTORY_INSERT),
        re.compile(r"\baction_status_change\b"),
        "eko406_fault",
        nth=2,
    ),
    "visit-write": lambda engine: FaultOn(
        engine, starts(VISIT_UPDATE), re.compile(r"\bvisit\b"), "eko406_fault"
    ),
    "read-back": lambda engine: FaultOn(
        engine,
        starts("SELECT customer.id"),
        READ_BACK,
        "FROM eko406_fault AS customer",
        armed=starts(HISTORY_INSERT),
    ),
}


@pytest.fixture(params=sorted(FAULTS))
def fault(request: pytest.FixtureRequest, crm: Crm, scene: Scene) -> Iterator[FaultOn]:
    installed: FaultOn = FAULTS[request.param](crm.app.state.database.engine)
    try:
        yield installed
    finally:
        installed.remove()


def test_k04_a_failure_in_any_part_leaves_everything_as_before_and_a_retry_applies_it(
    scene: Scene, fault: FaultOn
) -> None:
    before = owned_rows(scene.crm.pg)
    failed = archive(scene.rep_a, scene.customer)
    assert fault.fired == 1
    assert (failed.status_code, failed.json()) == UNAVAILABLE
    assert not [text for text in TEXTS if text in failed.text]
    assert archived_at(scene.crm.pg, scene.customer) is None
    assert read_json(scene.rep_a, scene.customer)["archived"] is False
    assert all(not rows for rows in changed_rows(before, owned_rows(scene.crm.pg)).values())

    fault.remove()
    retried = archive(scene.rep_a, scene.customer)
    assert retried.status_code == 200, retried.text[:300]
    assert retried.json()["archived"] is True
    scene.assert_every_effect_once()


def test_k04_contrast_with_no_fault_the_same_archive_applies_every_effect(scene: Scene) -> None:
    assert archive(scene.rep_a, scene.customer).status_code == 200
    scene.assert_every_effect_once()


class SecondArchiveAfterTheFirstsUpdate:
    """Test instrumentation on the application's own engine: right after the first archive's
    customer `UPDATE` runs, the clock moves on and a second archive of the same customer is sent
    from a thread; the first request goes on only once PostgreSQL shows that second `UPDATE`
    waiting on a lock, so the two meet on the customer row in that order every time."""

    def __init__(
        self, engine: Engine, pg: Postgres, browser: Browser, customer_id: str, clock: FakeClock
    ) -> None:
        self.engine = engine
        self.pg = pg
        self.browser = browser
        self.customer_id = customer_id
        self.clock = clock
        self.fired = 0
        self.answers: list[httpx.Response] = []
        self.thread: threading.Thread | None = None
        event.listen(engine, "after_cursor_execute", self._ran)

    def _send(self) -> None:
        self.answers.append(archive(self.browser, self.customer_id))

    def _second_is_waiting(self) -> bool:
        rows = self.pg.rows(
            "SELECT count(*) FROM pg_stat_activity WHERE wait_event_type = 'Lock' "
            "AND query LIKE %s",
            (CUSTOMER_UPDATE + "%",),
        )
        return bool(rows[0][0])

    def _ran(self, conn: Connection, cursor: Any, statement: str, *rest: Any) -> None:
        if self.fired or not statement.startswith(CUSTOMER_UPDATE):
            return
        self.fired += 1
        self.clock.at = LATER
        self.thread = threading.Thread(target=self._send)
        self.thread.start()
        deadline = time.monotonic() + LOCK_WAIT_SECONDS
        while not self._second_is_waiting():
            assert time.monotonic() < deadline, "the second archive never waited on the row"
            time.sleep(0.05)

    def remove(self) -> None:
        event.remove(self.engine, "after_cursor_execute", self._ran)


def test_k04_edge_a_double_submit_applies_the_effects_once_at_the_first_instant(
    crm: Crm, scene: Scene
) -> None:
    second = crm.login(REP_A, ["rep"])
    hook = SecondArchiveAfterTheFirstsUpdate(
        crm.app.state.database.engine, crm.pg, second, scene.customer, scene.clock
    )
    try:
        first = archive(scene.rep_a, scene.customer)
    finally:
        hook.remove()
    assert hook.thread is not None
    hook.thread.join(LOCK_WAIT_SECONDS)
    assert hook.fired == 1
    [other] = hook.answers
    assert (first.status_code, other.status_code) == (200, 200)
    assert other.content == first.content
    assert archived_at(crm.pg, scene.customer) == NOW
    scene.assert_every_effect_once()
