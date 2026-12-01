"""EKO-4-08 carriers: EKO-4-02's (the shipped `create_app()` on real PostgreSQL 18 and the local
OIDC stub, a real session per synthetic staff member, the application's clock the test's), bound
here by name, and the instrumentation that empties a visit write's read-back. Every value is
synthetic (ADR-0005).
"""

import logging
import uuid
from collections.abc import Iterator
from typing import Any

import pytest
from sqlalchemy import Connection, Engine, event

from tests.runtime.eko301.conftest import Crm
from tests.runtime.eko402 import conftest as eko402

pg = eko402.pg
clean = eko402.clean
stub = eko402.stub
clock = eko402.clock
make_app = eko402.make_app
browser_for = eko402.browser_for
clean_customers = eko402.clean_customers
crm = eko402.crm

VISIT_WRITES = ("INSERT INTO visit ", "UPDATE visit SET ")
# The request layer's logger: it writes the one record of an unhandled exception and answers 500.
REQUEST_LOGGER = "app.main"
# The statement `_find` sends: the visit's columns first, under the visit's own scope.
VISIT_READ_BACK = "SELECT visit.id, visit.starts_at, "


class EmptyReadBack:
    """Test instrumentation on the application's own engine. Once armed, the first visit read
    that follows a visit write on the same connection runs with the written visit's identifier
    swapped for a fresh one: PostgreSQL really runs that SELECT and finds nothing, while the
    written row stays in the request's open transaction. Nothing is deleted or rewritten, so
    whether the row survives depends only on whether the store commits."""

    def __init__(self, engine: Engine, *, armed: bool) -> None:
        self.engine = engine
        self.armed = armed
        self.fired = 0
        self.inserted: list[str] = []
        self.written: dict[Connection, set[uuid.UUID]] = {}
        event.listen(engine, "before_cursor_execute", self._before, retval=True)

    def _before(
        self,
        conn: Connection,
        cursor: Any,
        statement: str,
        parameters: Any,
        *rest: Any,
    ) -> tuple[str, Any]:
        if statement.startswith(VISIT_WRITES) and isinstance(parameters, dict):
            if statement.startswith("INSERT"):
                self.inserted.append(str(parameters["id"]))
            # The identifiers the write names: the visit's, and for an insert its customer's.
            self.written[conn] = {v for v in parameters.values() if isinstance(v, uuid.UUID)}
            return statement, parameters
        written = self.written.pop(conn, None)
        if (
            not self.armed
            or self.fired
            or not written
            or not statement.startswith(VISIT_READ_BACK)
            or not isinstance(parameters, dict)
        ):
            return statement, parameters
        swapped = {k: uuid.uuid4() if v in written else v for k, v in parameters.items()}
        assert swapped != parameters, "the read-back named no identifier the write named"
        self.fired += 1
        return statement, swapped

    def remove(self) -> None:
        event.remove(self.engine, "before_cursor_execute", self._before)


class Unhandled(logging.Handler):
    """The exceptions the request layer recorded as unhandled, as type and message: what tells
    the store's read-back guard from any other failure behind the same 500."""

    def __init__(self) -> None:
        super().__init__(logging.ERROR)
        self.failures: list[tuple[type[BaseException], str]] = []

    def emit(self, record: logging.LogRecord) -> None:
        if record.exc_info and record.exc_info[1] is not None:
            self.failures.append((type(record.exc_info[1]), str(record.exc_info[1])))


@pytest.fixture
def unhandled() -> Iterator[Unhandled]:
    handler = Unhandled()
    logger = logging.getLogger(REQUEST_LOGGER)
    logger.addHandler(handler)
    try:
        yield handler
    finally:
        logger.removeHandler(handler)


def install(crm: Crm, *, armed: bool) -> Iterator[EmptyReadBack]:
    # The engine the store uses: the one `hide_result_rows` wraps, never a derived one (ADR-0005).
    installed = EmptyReadBack(crm.app.state.database.engine, armed=armed)
    try:
        yield installed
    finally:
        installed.remove()


# Each requests its test module's `scene`, so the scene's own plan runs before the hook exists.
@pytest.fixture
def empties(crm: Crm, scene: object) -> Iterator[EmptyReadBack]:
    yield from install(crm, armed=True)


@pytest.fixture
def watches(crm: Crm, scene: object) -> Iterator[EmptyReadBack]:
    yield from install(crm, armed=False)
