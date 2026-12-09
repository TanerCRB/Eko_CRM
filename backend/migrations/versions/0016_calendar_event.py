"""The event record, the visit's Unsynchronised flag, the visit jobs and the held link (EKO-5-02;
expand only: two new tables, one new nullable column, two CHECK constraints widened).

Revision ID: 0016
Revises: 0015
Create Date: 2026-12-08

Nothing existing is rewritten, backfilled or dropped. The previous release (EKO-5-01) writes only
`revoke_link` jobs, the three old link states and no job position, so it runs on this schema
unchanged (ADR-0004 *Expand -> deploy -> contract*, ADR-0004-C13). Identifiers are UUIDv4 values
the application generates; no column has a sequence, identity or default the database evaluates,
and every instant comes from the application's clock (ADR-0002-C13). Lock and statement timeouts
come from `migrate` (ADR-0004 addendum 2026-10-29), never from here.

- `calendar_event` is the record of a visit's event (ADR-0006 *Background work*, *The event record
  comes first*; the EKO-5-02 addendum draft, section 2): written in the visit change's own
  transaction before the first attempt, read and changed by the worker; not an owned table and
  serving no request.
- `visit_calendar_sync` holds the visit's Unsynchronised flag outside the visit table (Q-A2 A);
  a visit with no row is not flagged. Not an owned table.
- `background_job.kind` admits the three visit jobs; `background_job.position` orders the jobs of
  one event record (Q-A6 A: per-visit order, ties at one instant included), NULL for link jobs.
- `calendar_link.state` admits `held_unused` (C-3 A, Q-A5 A).

ADR-0005 classification (ADR-0005-C1; the EKO-5-02 addendum draft, *Schema and categories*):
- `calendar_event.id`, `calendar_event.event_id`: not personal data beyond the visit identifier.
- `calendar_event.visit_id`, `calendar_event.owner_subject` (in the reference set, ADR-0005-C21),
  `calendar_event.state`, `calendar_event.create_sent_at`, `calendar_event.confirmed_at`,
  `calendar_event.synced_starts_at`, `calendar_event.synced_ends_at`,
  `calendar_event.written_updated_at`, `calendar_event.sending_starts_at`,
  `calendar_event.sending_ends_at`, `calendar_event.created_at`: PD-C4.
- `visit_calendar_sync.visit_id`, `visit_calendar_sync.unsynchronised`: PD-C4.
- `background_job.position`: not personal data; `due_at`, `created_at` of visit jobs: PD-C4.
- `calendar_link.state`: PD-S3, unchanged.
No column holds a customer field value, event content or a provider message.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0016"
down_revision: str | None = "0015"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_EVENT_STATES = "'pending', 'confirmed', 'deleted', 'removal_not_carried_out'"
_OLD_JOB_KINDS = "'revoke_link'"
_JOB_KINDS = "'revoke_link', 'create_event', 'update_event', 'delete_event'"
_OLD_LINK_STATES = "'linked', 'access_lost', 'unlinked'"
_LINK_STATES = "'linked', 'access_lost', 'unlinked', 'held_unused'"


def _widen(table: str, name: str, condition: str) -> None:
    # A plain re-add: `migrate` runs every revision in one transaction, so the DROP's ACCESS
    # EXCLUSIVE lock is held to the commit anyway and NOT VALID then VALIDATE would gain nothing.
    # Both tables are small; on a large table this needs a migration of its own.
    op.drop_constraint(op.f(name), table, type_="check")
    op.create_check_constraint(op.f(name), table, condition)


def upgrade() -> None:
    op.create_table(
        "calendar_event",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("visit_id", sa.Uuid(), nullable=False),
        sa.Column("owner_subject", sa.Text(collation="C"), nullable=False),
        sa.Column("event_id", sa.Text(collation="C"), nullable=False),
        sa.Column("state", sa.Text(collation="C"), nullable=False),
        sa.Column("create_sent_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("confirmed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("synced_starts_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("synced_ends_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("written_updated_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("sending_starts_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("sending_ends_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(f"state IN ({_EVENT_STATES})", name=op.f("ck_calendar_event_state")),
        sa.ForeignKeyConstraint(
            ["visit_id"], ["visit.id"], name=op.f("fk_calendar_event_visit_id_visit")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_calendar_event")),
        sa.UniqueConstraint("event_id", name=op.f("uq_calendar_event_event_id")),
    )
    op.create_index(op.f("ix_calendar_event_visit_id"), "calendar_event", ["visit_id"])
    op.create_index(op.f("ix_calendar_event_owner_subject"), "calendar_event", ["owner_subject"])
    op.create_table(
        "visit_calendar_sync",
        sa.Column("visit_id", sa.Uuid(), nullable=False),
        sa.Column("unsynchronised", sa.Boolean(), nullable=False),
        sa.ForeignKeyConstraint(
            ["visit_id"], ["visit.id"], name=op.f("fk_visit_calendar_sync_visit_id_visit")
        ),
        sa.PrimaryKeyConstraint("visit_id", name=op.f("pk_visit_calendar_sync")),
    )
    op.add_column("background_job", sa.Column("position", sa.Integer(), nullable=True))
    op.create_index(
        "uq_background_job_record_position",
        "background_job",
        ["record_id", "position"],
        unique=True,
        postgresql_where=sa.text("position IS NOT NULL"),
    )
    _widen("background_job", "ck_background_job_kind", f"kind IN ({_JOB_KINDS})")
    _widen("calendar_link", "ck_calendar_link_state", f"state IN ({_LINK_STATES})")


def downgrade() -> None:
    _widen("calendar_link", "ck_calendar_link_state", f"state IN ({_OLD_LINK_STATES})")
    _widen("background_job", "ck_background_job_kind", f"kind IN ({_OLD_JOB_KINDS})")
    op.drop_index("uq_background_job_record_position", table_name="background_job")
    op.drop_column("background_job", "position")
    op.drop_table("visit_calendar_sync")
    op.drop_index(op.f("ix_calendar_event_owner_subject"), table_name="calendar_event")
    op.drop_index(op.f("ix_calendar_event_visit_id"), table_name="calendar_event")
    op.drop_table("calendar_event")
