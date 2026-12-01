"""Notes, third owned record (EKO-4-03; expand only, new table).

Revision ID: 0012
Revises: 0011
Create Date: 2026-11-30

Only creates a table no previous release names: nothing existing is altered, backfilled or
dropped, and the previous release runs on the schema unchanged (ADR-0004 *Expand -> deploy ->
contract*, ADR-0004-C13). Identifiers are UUIDv4 values the application generates; no column has a
sequence, identity or default the database evaluates, so a restored backup holds no counter that
could issue an identifier again (ADR-0006), and `created_at` comes from the application's clock
(ADR-0002-C13). `customer_id` is NOT NULL and `visit_id` nullable, each a foreign key with no
cascading action, so nothing in the schema deletes a note with its visit (VIS-12) and erasure finds
every note by customer (ADR-0005-C14; ADR-0003-C45). The table stores no owner: a note's owner is
its customer's, applied by join. Lock and statement timeouts come from `migrate` (ADR-0004
addendum 2026-10-29), never from here.

ADR-0005 classification (ADR-0005-C1, the EKO-4-03 ADR-0005 addendum):
- `note.id`: not personal data (an opaque identifier).
- `note.customer_id`, `note.visit_id`, `note.author_subject`, `note.by_manager`, `note.created_at`:
  PD-C4 (the note's links, its author, its manager mark and its creation instant).
- `note.text`: PD-C3 (the note text).
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0012"
down_revision: str | None = "0011"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "note",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("customer_id", sa.Uuid(), nullable=False),
        sa.Column("visit_id", sa.Uuid(), nullable=True),
        sa.Column("author_subject", sa.Text(collation="C"), nullable=False),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("by_manager", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["customer_id"],
            ["customer.id"],
            name=op.f("fk_note_customer_id_customer"),
        ),
        sa.ForeignKeyConstraint(
            ["visit_id"],
            ["visit.id"],
            name=op.f("fk_note_visit_id_visit"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_note")),
    )
    op.create_index(op.f("ix_note_customer_id"), "note", ["customer_id"])
    op.create_index(op.f("ix_note_visit_id"), "note", ["visit_id"])


def downgrade() -> None:
    op.drop_index(op.f("ix_note_visit_id"), table_name="note")
    op.drop_index(op.f("ix_note_customer_id"), table_name="note")
    op.drop_table("note")
