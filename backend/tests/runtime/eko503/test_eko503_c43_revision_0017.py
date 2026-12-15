"""EKO-5-03, revision 0017 (the draft addendum, section 1, Q-A8 A; ADR-0006-C43's last clause;
ADR-0004 addendum of 2026-11-26, *An expand step adding a record state*): after `alembic upgrade
head` `visit.awaiting_decision` is `NOT NULL` with the constant default `false`, a row an `INSERT`
does not name it in reads `false`, and the job queue admits the page-open read's kind and still
refuses any other.

Runtime, on real PostgreSQL 18 migrated by the shipped Alembic; every value is synthetic.
"""

import uuid

import psycopg
import pytest

from tests.runtime.eko301.conftest import REP_A
from tests.runtime.eko502.conftest import Mirror
from tests.runtime.eko503.conftest import mirrored

pytestmark = pytest.mark.runtime

GRANT = "rt-c43-503"


def test_eko503_c43_the_awaiting_decision_column_is_not_null_with_a_constant_false_default(
    mirror: Mirror,
) -> None:
    found = mirror.pg.rows(
        "SELECT is_nullable, column_default, data_type FROM information_schema.columns "
        "WHERE table_name = 'visit' AND column_name = 'awaiting_decision'"
    )
    assert found == [("NO", "false", "boolean")]


def test_eko503_c43_a_visit_planned_without_naming_it_is_not_awaiting(mirror: Mirror) -> None:
    rep = mirror.login(REP_A, ["rep"])
    mirror.link(rep, GRANT)
    visit_id, _ = mirrored(mirror, rep)
    assert mirror.pg.rows("SELECT awaiting_decision FROM visit WHERE id = %s", (visit_id,)) == [
        (False,)
    ]


def plant_job(mirror: Mirror, kind: str) -> None:
    mirror.pg.rows(
        "INSERT INTO background_job (id, kind, record_id, attempts, due_at, created_at) "
        "VALUES (%s, %s, %s, 0, now(), now()) RETURNING id",
        (str(uuid.uuid4()), kind, str(uuid.uuid4())),
    )


def test_eko503_c43_the_job_queue_admits_the_page_open_read(mirror: Mirror) -> None:
    plant_job(mirror, "read_calendar")

    # Contrast: a kind of no decision is still refused.
    with pytest.raises(psycopg.errors.CheckViolation) as refused:
        plant_job(mirror, "read_everything")
    assert refused.value.diag.constraint_name == "ck_background_job_kind"
