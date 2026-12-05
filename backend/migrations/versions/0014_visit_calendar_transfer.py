"""The calendar-transfer mark a reassignment writes (EKO-3-07; expand only, new table).

Revision ID: 0014
Revises: 0013
Create Date: 2026-12-03

Only creates a table no previous release names: nothing existing is altered, backfilled or
dropped, and the previous release runs on the schema unchanged (ADR-0004 *Expand -> deploy ->
contract*, ADR-0004-C13). One row per visit a reassignment moved, keyed by the visit's identifier,
a foreign key with no cascading action, so nothing in the schema deletes a mark with its visit
(the EKO-3-07 ADR-0006 addendum, ADR-0006-C27; G-4 A). No column holds a customer value and none
has a default the database evaluates: `reassigned_at` comes from the application's clock
(ADR-0002-C13). Lock and statement timeouts come from `migrate` (ADR-0004 addendum 2026-10-29),
never from here.

ADR-0005 classification (ADR-0005-C1, the EKO-3-07 ADR-0005 addendum, ADR-0005-C27):
- `visit_calendar_transfer.visit_id`, `visit_calendar_transfer.reassigned_at`: PD-C4 (the visit's
  link and the reassignment's instant).
- `visit_calendar_transfer.from_owner_subject`: PD-C4, as `visit.owner_subject` is; in the
  display-name copy's reference set (ADR-0005-C21).
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0014"
down_revision: str | None = "0013"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "visit_calendar_transfer",
        sa.Column("visit_id", sa.Uuid(), nullable=False),
        sa.Column("from_owner_subject", sa.Text(collation="C"), nullable=False),
        sa.Column("reassigned_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["visit_id"],
            ["visit.id"],
            name=op.f("fk_visit_calendar_transfer_visit_id_visit"),
        ),
        sa.PrimaryKeyConstraint("visit_id", name=op.f("pk_visit_calendar_transfer")),
    )


def downgrade() -> None:
    op.drop_table("visit_calendar_transfer")
