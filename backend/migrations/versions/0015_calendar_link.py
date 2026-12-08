"""Calendar links, link transactions and the worker's job queue (EKO-5-01; expand only, new
tables).

Revision ID: 0015
Revises: 0014
Create Date: 2026-12-04

Only creates three tables no previous release names: nothing existing is altered, backfilled or
dropped, and the previous release runs on the schema unchanged (ADR-0004 *Expand -> deploy ->
contract*, ADR-0004-C13). Identifiers are UUIDv4 values the application generates; no column has a
sequence, identity or default the database evaluates, and every instant comes from the
application's clock (ADR-0002-C13). Lock and statement timeouts come from `migrate` (ADR-0004
addendum 2026-10-29), never from here.

- `calendar_link` holds, for each staff member at most one row, exactly the items of ADR-0006
  *Token storage*: the subject, the refresh token sealed under the Google token encryption
  key (never in clear), the granted scope, the link state and the instants the link was made, last
  used successfully and lost; `id` is the record identifier a job names it by (ADR-0006
  *Background work*). No provider column (Q-A2 A) and no retry state (Q-A4 A).
- `calendar_link_transaction` binds a link to the session that started it (ADR-0006 *Binding to
  the rep's own session*): the subject, the session hash, the hash of the OAuth `state` and the
  sealed PKCE verifier; single use, deleted at completion and no later than 10 minutes after
  creation.
- `background_job` is the worker's job queue (ADR-0006 *Background work*; the EKO-5-01 ADR-0006
  addendum draft, section 4): a job names its record by identifier and holds its retry schedule,
  never a token, a provider message or a customer value. EKO-5-02 extends it by expand migrations.

The link state's CHECK holds `linked`, `access_lost` and `unlinked` only: "held unused" belongs to
the relink comparison, which EKO-5-02/EKO-5-06 build (G-1 A), and is added then by an expand
migration that widens the CHECK. The worker polls the queue (it sleeps until the earliest due
instant, at most 60 s); no LISTEN/NOTIFY is used. Both are the human's implementation decisions
on Issue #328 of 2026-12-04, before gate 2; polling is recorded in the EKO-5-01 ADR-0006
addendum draft.

Neither link table is an owned table (the EKO-5-01 addenda, Q-A6 A). Both `owner_subject` columns
join the reference set of the staff display-name copy in the same release (ADR-0005-C21, Q-A5 A).

ADR-0005 classification (ADR-0005-C1; the EKO-5-01 ADR-0005 addendum draft):
- `calendar_link.id`, `calendar_link_transaction.id`, `background_job.id`: not personal data
  (opaque identifiers).
- `calendar_link.owner_subject`, `calendar_link.token`, `calendar_link.state`,
  `calendar_link.linked_at`, `calendar_link.last_used_at`, `calendar_link.lost_at`: PD-S3.
- `calendar_link.granted_scope`: not personal data.
- `calendar_link_transaction.owner_subject`, `calendar_link_transaction.session_hash`,
  `calendar_link_transaction.state_hash`, `calendar_link_transaction.verifier`,
  `calendar_link_transaction.created_at`: PD-S3.
- `background_job.kind`, `background_job.record_id`, `background_job.attempts`: not personal data
  (the job's kind, the link's opaque identifier, a count).
- `background_job.due_at`, `background_job.created_at`: PD-S3 (instants of a staff member's unlink
  and its retries).
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0015"
down_revision: str | None = "0014"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_LINK_STATES = "'linked', 'access_lost', 'unlinked'"
_JOB_KINDS = "'revoke_link'"


def upgrade() -> None:
    op.create_table(
        "calendar_link",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("owner_subject", sa.Text(collation="C"), nullable=False),
        sa.Column("token", sa.LargeBinary(), nullable=True),
        sa.Column("granted_scope", sa.Text(collation="C"), nullable=False),
        sa.Column("state", sa.Text(collation="C"), nullable=False),
        sa.Column("linked_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("last_used_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("lost_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(f"state IN ({_LINK_STATES})", name=op.f("ck_calendar_link_state")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_calendar_link")),
        sa.UniqueConstraint("owner_subject", name=op.f("uq_calendar_link_owner_subject")),
    )
    op.create_table(
        "calendar_link_transaction",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("owner_subject", sa.Text(collation="C"), nullable=False),
        sa.Column("session_hash", sa.Text(collation="C"), nullable=False),
        sa.Column("state_hash", sa.Text(collation="C"), nullable=False),
        sa.Column("verifier", sa.LargeBinary(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_calendar_link_transaction")),
        sa.UniqueConstraint("state_hash", name=op.f("uq_calendar_link_transaction_state_hash")),
    )
    op.create_index(
        op.f("ix_calendar_link_transaction_owner_subject"),
        "calendar_link_transaction",
        ["owner_subject"],
    )
    op.create_index(
        op.f("ix_calendar_link_transaction_created_at"),
        "calendar_link_transaction",
        ["created_at"],
    )
    op.create_table(
        "background_job",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("kind", sa.Text(collation="C"), nullable=False),
        sa.Column("record_id", sa.Uuid(), nullable=False),
        sa.Column("attempts", sa.Integer(), nullable=False),
        sa.Column("due_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(f"kind IN ({_JOB_KINDS})", name=op.f("ck_background_job_kind")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_background_job")),
    )
    op.create_index(op.f("ix_background_job_due_at"), "background_job", ["due_at"])
    op.create_index(
        "uq_background_job_revoke_link",
        "background_job",
        ["record_id"],
        unique=True,
        postgresql_where=sa.text("kind = 'revoke_link'"),
    )


def downgrade() -> None:
    op.drop_index("uq_background_job_revoke_link", table_name="background_job")
    op.drop_index(op.f("ix_background_job_due_at"), table_name="background_job")
    op.drop_table("background_job")
    op.drop_index(
        op.f("ix_calendar_link_transaction_created_at"), table_name="calendar_link_transaction"
    )
    op.drop_index(
        op.f("ix_calendar_link_transaction_owner_subject"), table_name="calendar_link_transaction"
    )
    op.drop_table("calendar_link_transaction")
    op.drop_table("calendar_link")
