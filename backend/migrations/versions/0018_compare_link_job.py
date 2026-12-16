"""The relink comparison's job kind (EKO-5-05; expand only: one CHECK constraint widened).

Revision ID: 0018
Revises: 0017
Create Date: 2026-12-16

`background_job.kind` admits `compare_link`, the relink comparison the worker runs for a link
held unused until its outcome (the EKO-5-05 ADR-0006 addendum draft, section 1, Q-A1 A). No
column is added to any table and no row is rewritten; the link-state CHECK is unchanged. The
previous release never writes this kind and reads only the kinds it names, so it runs on this
schema unchanged (ADR-0004 *Expand -> deploy -> contract*). Lock and statement timeouts come from
`migrate` (ADR-0004 addendum 2026-10-29), never from here.

ADR-0005 classification (ADR-0005-C1):
- `background_job.due_at`, `created_at` of a `compare_link` job: PD-S3 (the link's use), as a
  `read_calendar` job's are; the job names the link by record identifier only (not personal
  data), and its `attempts` count is not personal data.
No column holds a token, a customer field value, event content or a provider message.
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0018"
down_revision: str | None = "0017"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_OLD_JOB_KINDS = "'revoke_link', 'create_event', 'update_event', 'delete_event', 'read_calendar'"
_JOB_KINDS = (
    "'revoke_link', 'create_event', 'update_event', 'delete_event', 'read_calendar', 'compare_link'"
)


def _widen(table: str, name: str, condition: str) -> None:
    # A plain re-add, as revisions 0016 and 0017 do: `migrate` runs every revision in one
    # transaction, so the DROP's ACCESS EXCLUSIVE lock is held to the commit anyway; the job queue
    # is small.
    op.drop_constraint(op.f(name), table, type_="check")
    op.create_check_constraint(op.f(name), table, condition)


def upgrade() -> None:
    _widen("background_job", "ck_background_job_kind", f"kind IN ({_JOB_KINDS})")


def downgrade() -> None:
    # The narrowed CHECK would refuse the rows of the kind it drops.
    op.execute("DELETE FROM background_job WHERE kind = 'compare_link'")
    _widen("background_job", "ck_background_job_kind", f"kind IN ({_OLD_JOB_KINDS})")
