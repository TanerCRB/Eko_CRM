"""EKO-4-12 carriers: EKO-3-07's, bound here by name, and three instruments on the application's own
engine: a read-back emptied after a write, an operation sent between a write and its read-back, and
a pool that gives out no further connection once an insert or an edit was refused. Every value is
synthetic (ADR-0005)."""

import threading
import time
import uuid
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from typing import Any

from sqlalchemy import Connection, Engine, event
from sqlalchemy.exc import IntegrityError
from sqlalchemy.exc import TimeoutError as PoolTimeout

from tests.runtime.eko301.conftest import Crm
from tests.runtime.eko307 import conftest as eko307
from tests.runtime.eko408 import conftest as eko408
from tests.support.pg_instance import Postgres

pg = eko307.pg
clean = eko307.clean
stub = eko307.stub
clock = eko307.clock
make_app = eko307.make_app
browser_for = eko307.browser_for
clean_customers = eko307.clean_customers
crm = eko307.crm
unhandled = eko408.unhandled

WAIT_SECONDS = 20


class EmptiedReadBack:
    """Once a statement starting with `write` wrote one row, the next one on that connection that
    starts with `read` runs with its identifiers swapped for fresh ones: PostgreSQL runs it and
    finds nothing, while the written row stays in the request's open transaction."""

    def __init__(self, write: str, read: str) -> None:
        self.write = write
        self.read = read
        self.fired = 0
        self.wrote: set[Connection] = set()

    def after(self, conn: Connection, cursor: Any, statement: str, *rest: Any) -> None:
        if statement.startswith(self.write) and cursor.rowcount == 1:
            self.wrote.add(conn)

    def before(
        self, conn: Connection, cursor: Any, statement: str, parameters: Any, *rest: Any
    ) -> tuple[str, Any]:
        if self.fired or conn not in self.wrote or not statement.startswith(self.read):
            return statement, parameters
        swapped = {
            k: uuid.uuid4() if isinstance(v, uuid.UUID) else v for k, v in parameters.items()
        }
        assert swapped != parameters, "the read-back named no identifier"
        self.fired += 1
        return statement, swapped


@contextmanager
def emptied(crm: Crm, write: str, read: str) -> Iterator[EmptiedReadBack]:
    engine: Engine = crm.app.state.database.engine
    hook = EmptiedReadBack(write, read)
    event.listen(engine, "after_cursor_execute", hook.after)
    event.listen(engine, "before_cursor_execute", hook.before, retval=True)
    try:
        yield hook
    finally:
        event.remove(engine, "after_cursor_execute", hook.after)
        event.remove(engine, "before_cursor_execute", hook.before)


def _lock_waiters(pg: Postgres) -> int:
    [(count,)] = pg.rows(
        "SELECT count(*) FROM pg_stat_activity WHERE usename = 'eko_app' "
        "AND wait_event_type = 'Lock'"
    )
    return int(count)


class SentAfterWrite:
    """Once a statement starting with `write` wrote one row, `operation` is sent from a thread; the
    writing request goes on when the operation has returned or waits on a lock."""

    def __init__(self, pg: Postgres, write: str, operation: Callable[[], Any]) -> None:
        self.pg = pg
        self.write = write
        self.fired = 0
        self.waited = False
        self.results: list[Any] = []
        self.thread = threading.Thread(target=lambda: self.results.append(operation()))

    def after(self, conn: Connection, cursor: Any, statement: str, *rest: Any) -> None:
        if self.fired or not statement.startswith(self.write) or cursor.rowcount != 1:
            return
        self.fired += 1
        self.thread.start()
        deadline = time.monotonic() + WAIT_SECONDS
        while self.thread.is_alive() and not self.waited:
            assert time.monotonic() < deadline, "the operation neither returned nor waited"
            self.waited = _lock_waiters(self.pg) > 0
            time.sleep(0.02)

    def result(self) -> Any:
        assert self.fired == 1, "the write did not run"
        self.thread.join(WAIT_SECONDS)
        assert len(self.results) == 1, "the operation did not return"
        return self.results[0]


@contextmanager
def sent_after(crm: Crm, write: str, operation: Callable[[], Any]) -> Iterator[SentAfterWrite]:
    engine: Engine = crm.app.state.database.engine
    hook = SentAfterWrite(crm.pg, write, operation)
    event.listen(engine, "after_cursor_execute", hook.after)
    try:
        yield hook
    finally:
        event.remove(engine, "after_cursor_execute", hook.after)


class SaturatedPool:
    """From the moment a statement violates a constraint, every further checkout ends as a
    saturated pool ends it: SQLAlchemy's pool timeout."""

    def __init__(self) -> None:
        self.refused = 0
        self.checkouts = 0

    def failed(self, context: Any) -> None:
        if isinstance(context.sqlalchemy_exception, IntegrityError):
            self.refused += 1

    def checkout(self, *_: Any) -> None:
        if self.refused:
            self.checkouts += 1
            raise PoolTimeout("no connection is free")


@contextmanager
def saturated_after_refusal(crm: Crm) -> Iterator[SaturatedPool]:
    engine: Engine = crm.app.state.database.engine
    hook = SaturatedPool()
    event.listen(engine, "handle_error", hook.failed)
    event.listen(engine, "checkout", hook.checkout)
    try:
        yield hook
    finally:
        event.remove(engine, "handle_error", hook.failed)
        event.remove(engine, "checkout", hook.checkout)
