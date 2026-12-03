"""EKO-4-07 K-01 (EKO-4-02 assumption A-06, accepted at gate 2 of #279; the ADR-0003 addendum of
2026-11-28, ADR-0003-C44): a move or reschedule refused because the visit's customer is archived,
with the customer restored between the refused scoped `UPDATE` and the read of the reason, is
still answered 409 `restore it first` and writes nothing. The reason is judged on what the
refused statement saw, not on a later read of the customer.

The interleave is deterministic: a listener on the application's own engine fires right after
the visit-change `UPDATE` returns with no row written and, before any further statement of that
request runs, commits the restore on a separate PostgreSQL connection. No sleep, thread or
polling. Runtime, on real PostgreSQL and the OIDC stub; every value is synthetic.
"""

from collections.abc import Callable, Iterator
from datetime import UTC, datetime
from typing import Any

import httpx
import pytest
from sqlalchemy import Connection, Engine, event

from tests.runtime.eko201.conftest import Browser, FakeClock
from tests.runtime.eko301.conftest import REP_A, Crm
from tests.runtime.eko305.conftest import read_json
from tests.runtime.eko401.conftest import (
    RESTORE_FIRST,
    customer,
    planned,
    raw_visit_row,
    status_and_json,
    visit_body,
)
from tests.runtime.eko402.conftest import DAY, change_body, edit, ok, reschedule, times_body
from tests.runtime.eko406.conftest import plant_archived
from tests.support.pg_instance import Postgres

pytestmark = pytest.mark.runtime

VISIT_UPDATE = "UPDATE visit SET "
RESTORE = "UPDATE customer SET archived_at = NULL WHERE id = %s"
# Well before the visit's end (11:00 Warsaw, 10:00Z), so Held cannot be the reason.
BEFORE = datetime(2026, 11, 30, 7, 0, tzinfo=UTC)
# 12:00 to 13:00 Warsaw (CET) on DAY: the start differs, so a wrongly accepted change sets Moved.
NEW_START = datetime(2026, 11, 30, 11, 0, tzinfo=UTC)
NEW_END = datetime(2026, 11, 30, 12, 0, tzinfo=UTC)

Change = Callable[[Browser, str], httpx.Response]


def edit_it(browser: Browser, visit_id: str) -> httpx.Response:
    return edit(browser, visit_id, change_body((DAY, "12:00"), (DAY, "13:00")))


def reschedule_it(browser: Browser, visit_id: str) -> httpx.Response:
    return reschedule(browser, visit_id, times_body((DAY, "12:00"), (DAY, "13:00")))


CHANGES = [
    pytest.param(edit_it, id="edit"),
    pytest.param(reschedule_it, id="reschedule"),
]


def restore_in_sql(pg: Postgres, customer_id: str) -> None:
    """The customer restored in its own committed transaction, as the restore operation writes
    it (`archived_at` cleared), on a connection the application does not hold."""
    with pg.connect(autocommit=True) as connection:
        # Bounded: a restore waiting on the request's open transaction would hang the request.
        connection.execute("SET lock_timeout = '5s'")
        connection.execute(RESTORE, (customer_id,))


class RestoreAfterRefusedUpdate:
    """Test instrumentation on the application's own engine: once a visit-change `UPDATE` has
    run and written no row, the customer is restored before the request sends anything else."""

    def __init__(self, engine: Engine, pg: Postgres, customer_id: str) -> None:
        self.engine = engine
        self.pg = pg
        self.customer_id = customer_id
        self.fired = 0
        event.listen(engine, "after_cursor_execute", self._ran)

    def _ran(self, conn: Connection, cursor: Any, statement: str, *rest: Any) -> None:
        if not statement.startswith(VISIT_UPDATE) or cursor.rowcount != 0:
            return
        self.fired += 1
        restore_in_sql(self.pg, self.customer_id)

    def remove(self) -> None:
        event.remove(self.engine, "after_cursor_execute", self._ran)


class Scene:
    def __init__(self, crm: Crm) -> None:
        self.crm = crm
        crm.app.state.clock = FakeClock(BEFORE)
        self.rep_a: Browser = crm.login(REP_A, ["rep"])
        self.customer_id = customer(self.rep_a, "Gospodarstwo K01 407")
        created = planned(self.rep_a, visit_body(self.customer_id, (DAY, "10:00"), (DAY, "11:00")))
        assert (created["state"], created["moved"]) == ("planned", False)
        self.visit_id: str = created["id"]
        # Archived past the application: since EKO-4-06 the archive cancels the Planned visit,
        # so this state is the A-2 legacy one or the #319 race (A-3 A).
        plant_archived(crm.pg, self.customer_id, BEFORE)
        assert read_json(self.rep_a, self.customer_id)["archived"] is True
        assert self.archived()

    def raw(self) -> str:
        return raw_visit_row(self.crm.pg, self.visit_id)

    def archived(self) -> bool:
        [(archived,)] = self.crm.pg.rows(
            "SELECT archived_at IS NOT NULL FROM customer WHERE id = %s", (self.customer_id,)
        )
        return bool(archived)


@pytest.fixture
def scene(crm: Crm) -> Scene:
    return Scene(crm)


@pytest.fixture
def hook(crm: Crm, scene: Scene) -> Iterator[RestoreAfterRefusedUpdate]:
    installed = RestoreAfterRefusedUpdate(crm.app.state.database.engine, crm.pg, scene.customer_id)
    try:
        yield installed
    finally:
        installed.remove()


@pytest.mark.parametrize("change", CHANGES)
def test_k01_restored_between_the_refused_update_and_the_reason_is_still_restore_first(
    scene: Scene, hook: RestoreAfterRefusedUpdate, change: Change
) -> None:
    before = scene.raw()
    answered = change(scene.rep_a, scene.visit_id)
    assert hook.fired == 1
    assert status_and_json(answered) == RESTORE_FIRST
    assert scene.raw() == before
    assert not scene.archived()


@pytest.mark.parametrize("change", CHANGES)
def test_k01_contrast_the_same_restore_committed_before_the_request_lets_it_change(
    scene: Scene, hook: RestoreAfterRefusedUpdate, change: Change
) -> None:
    before = scene.raw()
    restore_in_sql(scene.crm.pg, scene.customer_id)
    shown = ok(change(scene.rep_a, scene.visit_id))
    assert hook.fired == 0
    assert (shown["state"], shown["moved"]) == ("planned", True)
    assert datetime.fromisoformat(shown["starts_at"]) == NEW_START
    assert datetime.fromisoformat(shown["ends_at"]) == NEW_END
    assert scene.raw() != before
    assert not scene.archived()


@pytest.mark.parametrize("change", CHANGES)
def test_k01_baseline_with_no_restore_is_restore_first_and_writes_nothing(
    scene: Scene, change: Change
) -> None:
    before = scene.raw()
    assert status_and_json(change(scene.rep_a, scene.visit_id)) == RESTORE_FIRST
    assert scene.raw() == before
    assert scene.archived()
