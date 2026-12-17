"""EKO-5-05, revision 0018 (the addendum draft, section 1, Q-A1 A / C-6 A on #379; ADR-0006-C35 as
restated, its last clause): after `alembic upgrade head` the job queue admits the relink
comparison's kind besides the kinds revision 0017 admitted, still refuses any other, and no column
is added to the link or job table.

Runtime, on real PostgreSQL 18 migrated by the shipped Alembic; every value is synthetic.
"""

import uuid

import psycopg
import pytest

from tests.runtime.eko502.conftest import Mirror

pytestmark = pytest.mark.runtime

KINDS_AT_0017 = ("revoke_link", "create_event", "update_event", "delete_event", "read_calendar")
LINK_COLUMNS = ("id", "owner_subject", "token", "granted_scope", "state", "linked_at",
                "last_used_at", "lost_at")  # fmt: skip
JOB_COLUMNS = ("id", "kind", "record_id", "attempts", "due_at", "created_at", "position")


def plant_job(mirror: Mirror, kind: str) -> None:
    mirror.pg.rows(
        "INSERT INTO background_job (id, kind, record_id, attempts, due_at, created_at) "
        "VALUES (%s, %s, %s, 0, now(), now()) RETURNING id",
        (str(uuid.uuid4()), kind, str(uuid.uuid4())),
    )


def test_eko505_c35_the_job_queue_admits_the_relink_comparison(mirror: Mirror) -> None:
    for kind in (*KINDS_AT_0017, "compare_link"):
        plant_job(mirror, kind)

    # Contrast: a kind of no decision is still refused.
    with pytest.raises(psycopg.errors.CheckViolation) as refused:
        plant_job(mirror, "compare_everything")
    assert refused.value.diag.constraint_name == "ck_background_job_kind"


def columns(mirror: Mirror, table: str) -> tuple[str, ...]:
    return tuple(
        name
        for (name,) in mirror.pg.rows(
            "SELECT column_name FROM information_schema.columns WHERE table_name = %s "
            "ORDER BY ordinal_position",
            (table,),
        )
    )


def test_eko505_c35_no_column_is_added_to_the_link_or_job_table(mirror: Mirror) -> None:
    assert columns(mirror, "calendar_link") == LINK_COLUMNS
    assert columns(mirror, "background_job") == JOB_COLUMNS
