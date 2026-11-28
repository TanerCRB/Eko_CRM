"""EKO-4-02 K-06 (a), added by QA: the upgrade rewrites no visit whatever the date the suite runs.

The developer suite's "past" visit ends on 2026-11-29T10:00Z, past only for the test's frozen
clock. A backfill keyed on the database's clock (`UPDATE visit SET cancelled = true WHERE
ends_at < now()`) touched no planted row on a run before that instant, so the runtime half passed
it; only the static revision check refused it (EKO-4-02/M-33). Here one visit ended long before
any run and one starts long after, so a backfill on either side of the database's clock rewrites
a planted row on every run date. Runtime, on real PostgreSQL; every value is synthetic.
"""

import uuid
from datetime import UTC, datetime
from pathlib import Path

import pytest

from tests.runtime.eko301.conftest import REP_A
from tests.runtime.eko303.conftest import connect_to, new_database, rows_of, run_migrate, versions
from tests.runtime.eko402.test_eko402_k06_upgrade_rewrites_no_visit import (
    INSERT,
    NEW_COLUMNS,
    ROWS_AS_AT_0010,
    tree_as_of_0010,
)
from tests.support.pg_instance import Postgres

pytestmark = pytest.mark.runtime

SIDE = "eko402_qa_k06_side"
# Before and after any date this suite can run on.
LONG_AGO = (datetime(2001, 3, 1, 9, 0, tzinfo=UTC), datetime(2001, 3, 1, 10, 0, tzinfo=UTC))
FAR_AHEAD = (datetime(2091, 3, 1, 9, 0, tzinfo=UTC), datetime(2091, 3, 1, 10, 0, tzinfo=UTC))


def test_qa_k06_visits_ended_long_ago_or_far_ahead_are_not_rewritten(
    pg: Postgres, tmp_path: Path
) -> None:
    new_database(pg, SIDE)
    code, output = run_migrate(pg, SIDE, tree_as_of_0010(tmp_path))
    assert code == 0, output[-2000:]
    assert versions(pg, SIDE) == ["0010"]
    customer_id = str(uuid.uuid4())
    with connect_to(pg, SIDE) as connection:
        connection.execute(
            "INSERT INTO customer (id, name, country, owner_subject) VALUES (%s, %s, 'PL', %s)",
            (customer_id, "Gospodarstwo QA K06 402", REP_A),
        )
        for starts_at, ends_at in (LONG_AGO, FAR_AHEAD):
            connection.execute(
                INSERT, (str(uuid.uuid4()), customer_id, REP_A, starts_at, ends_at, None)
            )
    before = rows_of(pg, SIDE, "SELECT id::text, to_jsonb(v)::text FROM visit v ORDER BY id")
    assert len(before) == 2
    code, output = run_migrate(pg, SIDE)
    assert code == 0, output[-2000:]
    assert versions(pg, SIDE) == ["0011"]
    assert rows_of(pg, SIDE, ROWS_AS_AT_0010) == before
    assert {(row[1], row[2]) for row in rows_of(pg, SIDE, NEW_COLUMNS)} == {(False, False)}
