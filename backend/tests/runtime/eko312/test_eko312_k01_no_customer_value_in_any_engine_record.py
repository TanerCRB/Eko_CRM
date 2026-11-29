"""EKO-3-12 K-01 (ADR-0005 *What may appear in logs*, C-1 A; draft ADR-0005-C24): with every logger
captured at DEBUG or below, no customer value read through the application engine appears in any
log record of a rep's customer create, edit, read, list or archive.

The boundary is the in-process record, not the written line: each record's message, arguments and
`vars(record)` are read (`record_text`), because the released line form never interpolates a
foreign logger's arguments and would hide a leak this protection must close. The application is
the shipped app factory's, its engine built by `create_app_engine`.

Contrast: the same run with only the protection off (`hide_result_rows` replaced) carries a
marker in a `sqlalchemy.engine` result-row record at every step that reads a customer row; the
contrast fails if it captured no result-row record at all.
"""

import logging

import pytest

from tests.runtime.eko301.conftest import Crm
from tests.runtime.eko312.conftest import (
    CUSTOMER_MARKERS,
    CUSTOMER_ROW_STEPS,
    LONG_NOTE,
    PHONE_STORED,
    STREET,
    assert_rows_were_read,
    customer_reads,
    engine_records,
    leaks,
    read_in_worker_threads,
    row_leaks,
    row_records,
)

pytestmark = pytest.mark.runtime


@pytest.mark.parametrize("level", [logging.DEBUG, 1], ids=["debug", "level-1"])
def test_k01_no_customer_value_in_any_record_of_a_create_edit_read_or_list(
    crm: Crm, caplog: pytest.LogCaptureFixture, level: int
) -> None:
    run = customer_reads(crm, caplog, level)
    assert_rows_were_read(run)
    assert engine_records(run.records), "no engine record: the capture would be vacuous"
    assert read_in_worker_threads(run), "no engine record from a request worker thread"
    found = leaks(run.records, CUSTOMER_MARKERS)
    assert found == [], f"markers in records of {sorted({name for name, _ in found})}"


def test_k01_contrast_without_the_protection_a_result_row_record_carries_a_marker(
    unprotected_crm: Crm, caplog: pytest.LogCaptureFixture
) -> None:
    run = customer_reads(unprotected_crm, caplog)
    assert_rows_were_read(run)
    assert row_records(run.records), "no result-row record: the contrast saw nothing to hide"
    for name in CUSTOMER_ROW_STEPS:
        found = row_leaks(run.steps[name].records, CUSTOMER_MARKERS)
        assert found, f"step {name}: no marker in a result-row record"
    # The searched forms are the ones a record shows: past the display cut, `repr`-escaped, E.164.
    shown = {marker for _, marker in row_leaks(run.steps["read"].records, CUSTOMER_MARKERS)}
    assert {LONG_NOTE[:40], repr(STREET)[1:-1], PHONE_STORED} <= shown
