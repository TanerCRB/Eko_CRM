"""EKO-3-12 K-06, QA: the answers and the stored rows are the same with the protection on and off
while the engine's result-row logging is live, every logger at DEBUG.

The developer's K-06 test runs its reads with no capture, so `sqlalchemy.engine` stays at the
released WARNING; SQLAlchemy then builds no result-row logging at all, and a protection acting only
where a row is logged never runs there. A protection that replaced the values of the row a read
returns once its row is logged (QA mutation EKO-3-12/M-08) passed that test unchanged. Here the
same world is set up first, then every logger is raised to DEBUG and the same reads and edit run
through both applications; each run is shown to have made result-row records, so the
protected answers were produced on the path the protection changes.
"""

import logging
from collections.abc import Callable

import pytest

from tests.runtime.eko201.conftest import Browser
from tests.runtime.eko301.conftest import Crm
from tests.runtime.eko312.conftest import (
    ENGINE_LOGGER,
    assert_every_logger_at_debug,
    capture_every_logger,
    engine_records,
    row_records,
)
from tests.runtime.eko312.test_eko312_k06_answers_and_rows_unchanged import (
    World,
    every_row,
    two_apps,
)

pytestmark = [pytest.mark.runtime, pytest.mark.usefixtures("clean_copies")]

__all__ = ["two_apps"]


def test_qa_k06_answers_and_rows_are_the_same_with_the_protection_on_and_off_at_debug(
    crm: Crm,
    two_apps: tuple[Callable[[Browser], Browser], Callable[[Browser], Browser]],
    caplog: pytest.LogCaptureFixture,
) -> None:
    protected, unprotected = two_apps
    world = World(crm)
    before = every_row(crm.pg)
    capture_every_logger(caplog)
    assert_every_logger_at_debug()
    assert logging.getLogger(f"{ENGINE_LOGGER}.Engine").isEnabledFor(logging.DEBUG)

    # The unprotected run first: a protected run that changed a stored row cannot reach it.
    start = len(caplog.records)
    off = world.reads(unprotected)
    off_records = list(caplog.records[start:])
    start = len(caplog.records)
    on = world.reads(protected)
    on_records = list(caplog.records[start:])

    # Both runs read their rows with the engine's row logging live.
    assert engine_records(on_records), "the protected run made no engine record"
    assert row_records(off_records), "the unprotected run made no result-row record"
    assert on == off
    for name, (status, _, _) in on.items():
        assert status == 200, name
    assert every_row(crm.pg) == before
    assert world.edit(protected) == world.edit(unprotected)
