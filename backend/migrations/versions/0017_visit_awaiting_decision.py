"""The visit's Awaiting-decision state and the page-open read's job kind (EKO-5-03; expand only: one
new column on a table holding rows, one CHECK constraint widened).

Revision ID: 0017
Revises: 0016
Create Date: 2026-12-14

`visit.awaiting_decision` is NOT NULL with the constant default `false` (ADR-0004 addendum of
2026-11-26, "An expand step adding a record state"; the EKO-5-03 addendum draft, section 1, Q-A8
A): no existing row is rewritten, every existing visit is not Awaiting decision after the step, and
an `INSERT` by the previous release, which does not name the column, stores a visit that is not.
The previous release answers a visit in this state as Planned or Held, the state's default
meaning. The default is a constant, never a value the database evaluates from its clock
(ADR-0002-C13). `background_job.kind` admits `read_calendar`, the page-open read the worker runs
(the addendum draft, section 6, Q-A3 A); the previous release never writes it and reads only the
kinds it names, so it runs on this schema unchanged (ADR-0004 *Expand -> deploy -> contract*). Lock
and statement timeouts come from `migrate` (ADR-0004 addendum 2026-10-29), never from here.

ADR-0005 classification (ADR-0005-C1):
- `visit.awaiting_decision`: PD-C4 (the visit's state).
- `background_job.due_at`, `created_at` of a `read_calendar` job: PD-S3 (the link's use), as the
  revocation job's are; the job names the link by record identifier only.
No column holds a customer field value, event content or a provider message.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0017"
down_revision: str | None = "0016"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_OLD_JOB_KINDS = "'revoke_link', 'create_event', 'update_event', 'delete_event'"
_JOB_KINDS = "'revoke_link', 'create_event', 'update_event', 'delete_event', 'read_calendar'"


def _widen(table: str, name: str, condition: str) -> None:
    # A plain re-add, as revision 0016 does: `migrate` runs every revision in one transaction, so
    # the DROP's ACCESS EXCLUSIVE lock is held to the commit anyway; the job queue is small.
    op.drop_constraint(op.f(name), table, type_="check")
    op.create_check_constraint(op.f(name), table, condition)


def upgrade() -> None:
    op.add_column(
        "visit",
        sa.Column("awaiting_decision", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    _widen("background_job", "ck_background_job_kind", f"kind IN ({_JOB_KINDS})")


def downgrade() -> None:
    _widen("background_job", "ck_background_job_kind", f"kind IN ({_OLD_JOB_KINDS})")
    op.drop_column("visit", "awaiting_decision")
