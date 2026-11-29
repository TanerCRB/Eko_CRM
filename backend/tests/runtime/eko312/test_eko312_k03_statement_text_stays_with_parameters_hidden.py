"""EKO-3-12 K-03 (G-1 A; Definition of done item 5): raising the level does not blind the statement
log. In K-01's run, the application engine's in-process records still hold the SQL text of the
create's insert, the edit's update, the single read, the list and the duplicate lookup, and every
statement's parameters are shown hidden by `hide_parameters`, carrying no marker.

Every `sqlalchemy.engine` record at INFO or above has one of the forms the engine writes with
parameters hidden: a statement's SQL text, the hidden-parameters notice, or a transaction verb.
A parameter record (`[...] {...}`, written once `hide_parameters` is off) has none of them.

Contrast: the same run with `sqlalchemy.engine` at WARNING captures no engine record at all, so
the check observes the logger and is not a constant.
"""

import logging
import re

import pytest

from tests.runtime.eko301.conftest import Crm
from tests.runtime.eko312.conftest import (
    CUSTOMER_MARKERS,
    ENGINE_LOGGER,
    HIDDEN_PARAMETERS,
    Run,
    customer_reads,
    engine_records,
    leaks,
)

pytestmark = pytest.mark.runtime

NOTICE = re.compile(r"\[[^\]]*\] " + re.escape(HIDDEN_PARAMETERS))
VERBS = {"BEGIN (implicit)", "COMMIT", "ROLLBACK"}
STATEMENT = re.compile(r"(?:SELECT|INSERT|UPDATE|DELETE|WITH)\b")
# Fragments of the SQL text each step's statement holds.
EXPECTED = {
    "create-full": (
        "INSERT INTO customer (",
        "INSERT INTO customer_contact (",
        " AS name_and_town",
    ),
    "edit": ("UPDATE customer SET",),
    "read": ("FROM customer LEFT OUTER JOIN customer_contact",),
    "list-many": ("FROM customer", "ORDER BY customer.id"),
}


def statement_records(run: Run, step: str | None = None) -> list[logging.LogRecord]:
    records = run.records if step is None else run.steps[step].records
    return [r for r in engine_records(records) if r.levelno >= logging.INFO]


def test_k03_the_statement_text_stays_and_every_parameter_is_hidden(
    crm: Crm, caplog: pytest.LogCaptureFixture
) -> None:
    run = customer_reads(crm, caplog)
    for step, fragments in EXPECTED.items():
        texts = [r.getMessage() for r in statement_records(run, step)]
        for fragment in fragments:
            assert any(fragment in t for t in texts), f"{step}: no statement holding {fragment!r}"
    messages = [r.getMessage() for r in statement_records(run)]
    statements = [m for m in messages if STATEMENT.match(m)]
    notices = [m for m in messages if NOTICE.fullmatch(m)]
    others = [m[:80] for m in messages if m not in VERBS and m not in statements + notices]
    assert others == [], "an engine record of an unexpected form"
    assert statements and len(notices) == len(statements)
    assert leaks(statement_records(run), CUSTOMER_MARKERS) == []


def test_k03_contrast_with_the_engine_logger_at_warning_no_statement_is_captured(
    crm: Crm, caplog: pytest.LogCaptureFixture
) -> None:
    run = customer_reads(crm, caplog, engine_level=logging.WARNING)
    assert logging.getLogger(ENGINE_LOGGER).getEffectiveLevel() == logging.WARNING
    # Only the engine's loggers were raised: the capture itself stayed at DEBUG.
    assert caplog.handler.level <= logging.DEBUG
    assert logging.root.getEffectiveLevel() <= logging.DEBUG
    assert logging.getLogger("sqlalchemy").getEffectiveLevel() <= logging.DEBUG
    assert engine_records(run.records) == []
