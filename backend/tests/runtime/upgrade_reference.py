"""The reference a pre-upgrade snapshot is compared with after an upgrade (EKO-5-02, D-5 on #329).

Head code cannot serve a database still at an earlier revision (since revision 0016 the visit read
joins a table that revision adds; in production the backend refuses such a revision anyway,
ADR-0004-C13). So the rows stored before an upgrade are taken by SQL, byte-equal, and restored into
a database of its own at head; what head code answers on that database is what it must answer on
the upgraded one. Every value is synthetic (ADR-0005).
"""

import json
from typing import Any

from psycopg import sql

from tests.runtime.eko303.conftest import connect_to, new_database, run_migrate, versions
from tests.runtime.lab import SHIPPED_HEAD
from tests.support.pg_instance import Postgres

# The order the snapshot's tables are restored in, for their foreign keys.
RESTORE_ORDER = ("customer", "customer_contact", "visit", "note", "action", "action_status_change")


def head_twin(pg: Postgres, name: str, rows: dict[str, list[tuple[Any, ...]]]) -> None:
    """A new database `name` at head holding exactly the snapshot's rows, each restored from its
    `to_jsonb` text, the second item of each snapshot row."""
    new_database(pg, name)
    code, output = run_migrate(pg, name)
    assert code == 0, output[-2000:]
    assert versions(pg, name) == [SHIPPED_HEAD]
    unknown = set(rows) - set(RESTORE_ORDER)
    assert not unknown, unknown
    with connect_to(pg, name) as connection:
        for table in (t for t in RESTORE_ORDER if t in rows):
            for row in rows[table]:
                # Only the columns the snapshot holds: a column a later revision added takes its
                # default, as the upgrade gave it (since EKO-5-03, revision 0017's
                # `visit.awaiting_decision`).
                columns = sql.SQL(", ").join(map(sql.Identifier, json.loads(row[1])))
                statement = sql.SQL(
                    "INSERT INTO {table} ({columns}) SELECT {columns} "
                    "FROM jsonb_populate_record(NULL::{table}, %s::jsonb)"
                ).format(table=sql.Identifier(table), columns=columns)
                connection.execute(statement, (row[1],))
