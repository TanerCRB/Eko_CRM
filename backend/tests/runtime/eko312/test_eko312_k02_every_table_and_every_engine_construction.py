"""EKO-3-12 K-02 (C-2 A; draft ADR-0005-C24, part 3): the protection covers every row read through
an engine built by the application's engine construction, whatever the table and whichever
process built the engine, not only the customer store's reads.

In-process half: the manager's reps list (a staff display name), a visit read (its own address),
an authenticated request (its stored session row), a login callback (its login-transaction row,
returned by the `DELETE ... RETURNING` that consumes it), and a row of a table no application
store reads, through an engine built by `Database.from_settings` with no app factory involved,
by a scalar, a first-row and a full fetch. The ad-hoc value is never in the SQL text or a
parameter, so the check measures the row record, not the statement record.

Process half: `engine_probe` builds the engine in a fresh interpreter as `worker` does, with the
process's logging installed before or after the engine, and reads the ad-hoc row there.
"""

import json
import os
import subprocess
import sys

import pytest

from tests.runtime.eko301.conftest import Crm
from tests.runtime.eko312.conftest import (
    ADHOC_VALUE,
    STAFF_NAME,
    TABLE_STEPS,
    engine_records,
    leaks,
    other_table_reads,
    row_leaks,
)
from tests.support.pg_instance import BACKEND, Postgres

pytestmark = pytest.mark.runtime


def test_k02_no_value_of_any_table_in_any_record(
    crm: Crm,
    caplog: pytest.LogCaptureFixture,
    monkeypatch: pytest.MonkeyPatch,
    clean_copies: None,
    adhoc_row: str,
) -> None:
    reads = other_table_reads(crm, caplog, monkeypatch)
    assert STAFF_NAME in {e["name"] for e in reads.answers["reps"].json()["items"]}
    assert reads.answers["visit"].json()["own_address"].startswith("Pole Znacznikowe 312")
    assert [str(v) for v in reads.answers["adhoc"]] == [
        ADHOC_VALUE,
        f"('{ADHOC_VALUE}',)",
        f"[('{ADHOC_VALUE}',)]",
    ]
    assert engine_records(reads.run.records), "no engine record: the capture would be vacuous"
    for table, markers in reads.markers.items():
        assert leaks(reads.run.records, markers) == [], table


def test_k02_contrast_without_the_protection_each_tables_marker_is_in_a_row_record(
    unprotected_crm: Crm,
    caplog: pytest.LogCaptureFixture,
    monkeypatch: pytest.MonkeyPatch,
    clean_copies: None,
    adhoc_row: str,
) -> None:
    reads = other_table_reads(unprotected_crm, caplog, monkeypatch)
    for table, steps in TABLE_STEPS.items():
        for step in steps:
            found = row_leaks(reads.run.steps[step].records, reads.markers[table])
            assert found, f"{table} at step {step}: no marker in a result-row record"


def test_k02_edge_the_adhoc_value_is_in_no_statement_or_parameter_record(
    unprotected_crm: Crm,
    caplog: pytest.LogCaptureFixture,
    monkeypatch: pytest.MonkeyPatch,
    clean_copies: None,
    adhoc_row: str,
) -> None:
    reads = other_table_reads(unprotected_crm, caplog, monkeypatch)
    adhoc = [
        r for name, s in reads.run.steps.items() if name.startswith("adhoc") for r in s.records
    ]
    statements = [r for r in engine_records(adhoc) if r.msg != "Row %r"]
    assert statements, "no statement record of the ad-hoc reads"
    assert leaks(statements, reads.markers["adhoc"]) == []


def probe(pg: Postgres, order: str, protection: str) -> dict[str, int]:
    """`engine_probe` in a fresh interpreter: counts only, never a value, on its standard output."""
    env = {**os.environ, **pg.app_env(), "PYTHONPATH": str(BACKEND)}
    done = subprocess.run(
        [sys.executable, "-m", "tests.runtime.eko312.engine_probe", order, protection],
        cwd=BACKEND,
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=120,
        check=False,
    )
    assert done.returncode == 0, done.stderr[-2000:]
    counts: dict[str, int] = json.loads(done.stdout.strip().splitlines()[-1])
    return counts


@pytest.mark.parametrize("order", ["logging-then-engine", "engine-then-logging"])
def test_k02_an_engine_built_in_a_worker_process_carries_no_row_value(
    pg: Postgres, adhoc_row: str, order: str
) -> None:
    counts = probe(pg, order, "on")
    assert counts["engine_records"] > 0, counts
    assert counts["at_debug"] == 1, counts
    assert counts["fetched"] == 3, counts
    assert counts["leaking_records"] == 0, counts


@pytest.mark.parametrize("order", ["logging-then-engine", "engine-then-logging"])
def test_k02_contrast_the_same_process_without_the_protection_leaks(
    pg: Postgres, adhoc_row: str, order: str
) -> None:
    counts = probe(pg, order, "off")
    assert counts["row_records"] > 0, counts
    assert counts["leaking_records"] > 0, counts
