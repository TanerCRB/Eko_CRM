"""Actions and their status changes, fourth owned record (EKO-4-04; expand only, new tables).

Revision ID: 0013
Revises: 0012
Create Date: 2026-12-01

Only creates two tables no previous release names: nothing existing is altered, backfilled or
dropped, and the previous release runs on the schema unchanged (ADR-0004 *Expand -> deploy ->
contract*, ADR-0004-C13). Identifiers are UUIDv4 values the application generates; no column has a
sequence, identity or default the database evaluates, so a restored backup holds no counter that
could issue an identifier again (ADR-0006), and every instant comes from the application's clock
(ADR-0002-C13). `action.note_id`, `action.customer_id` and `action_status_change.action_id` are NOT
NULL, each a foreign key with no cascading action, so erasure finds every action by its customer
and its note and every status change by its action (ADR-0005-C14, the EKO-4-04 ADR-0005 addendum).
An action's scope owner is its customer's owner, applied by join; `action.owner_subject` is the
ACT-1 owner, which decides who changes it and never who reads it (the EKO-4-04 ADR-0003 addendum).
The due date is a Europe/Warsaw calendar date with no time of day (ADR-0002 *Now, today*);
Overdue is computed when an action is read and has no column. A status change's `position`
orders the changes of one action in the order they were recorded, independent of the clock. Lock
and statement timeouts come from `migrate` (ADR-0004 addendum 2026-10-29), never from here.

ADR-0005 classification (ADR-0005-C1, the EKO-4-04 ADR-0005 addendum):
- `action.id`, `action_status_change.id`: not personal data (opaque identifiers).
- `action.note_id`, `action.customer_id`, `action.owner_subject`, `action.author_subject`,
  `action.due_date`, `action.status`, `action.by_manager`, `action.created_at`: PD-C4 (the
  action's links, owner, author, due date, status, manager mark and creation instant).
- `action.description`: PD-C3 (the action description).
- `action_status_change.action_id`, `action_status_change.position`,
  `action_status_change.from_status`, `action_status_change.to_status`,
  `action_status_change.changer_subject`, `action_status_change.by_manager`,
  `action_status_change.changed_at`: PD-C4 (a status change, its order, who made it and when).
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0013"
down_revision: str | None = "0012"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_STATUSES = "'to_do', 'in_progress', 'done', 'cancelled'"


def upgrade() -> None:
    op.create_table(
        "action",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("note_id", sa.Uuid(), nullable=False),
        sa.Column("customer_id", sa.Uuid(), nullable=False),
        sa.Column("owner_subject", sa.Text(collation="C"), nullable=False),
        sa.Column("author_subject", sa.Text(collation="C"), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("due_date", sa.Date(), nullable=True),
        sa.Column("status", sa.Text(collation="C"), nullable=False),
        sa.Column("by_manager", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(f"status IN ({_STATUSES})", name=op.f("ck_action_status")),
        sa.ForeignKeyConstraint(
            ["note_id"],
            ["note.id"],
            name=op.f("fk_action_note_id_note"),
        ),
        sa.ForeignKeyConstraint(
            ["customer_id"],
            ["customer.id"],
            name=op.f("fk_action_customer_id_customer"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_action")),
    )
    op.create_index(op.f("ix_action_note_id"), "action", ["note_id"])
    op.create_index(op.f("ix_action_customer_id"), "action", ["customer_id"])
    op.create_table(
        "action_status_change",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("action_id", sa.Uuid(), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("from_status", sa.Text(collation="C"), nullable=False),
        sa.Column("to_status", sa.Text(collation="C"), nullable=False),
        sa.Column("changer_subject", sa.Text(collation="C"), nullable=False),
        sa.Column("by_manager", sa.Boolean(), nullable=False),
        sa.Column("changed_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            f"from_status IN ({_STATUSES})", name=op.f("ck_action_status_change_from_status")
        ),
        sa.CheckConstraint(
            f"to_status IN ({_STATUSES})", name=op.f("ck_action_status_change_to_status")
        ),
        sa.ForeignKeyConstraint(
            ["action_id"],
            ["action.id"],
            name=op.f("fk_action_status_change_action_id_action"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_action_status_change")),
        sa.UniqueConstraint(
            "action_id", "position", name=op.f("uq_action_status_change_action_id")
        ),
    )


def downgrade() -> None:
    op.drop_table("action_status_change")
    op.drop_index(op.f("ix_action_customer_id"), table_name="action")
    op.drop_index(op.f("ix_action_note_id"), table_name="action")
    op.drop_table("action")
