"""The visit's Moved flag and Cancelled fact (EKO-4-02; expand only, on a table holding rows).

Revision ID: 0011
Revises: 0010
Create Date: 2026-11-28

Adds two boolean columns, each NOT NULL with the constant default `false` (ADR-0004 addendum of
2026-11-26, "An expand step adding a record state"): no existing row is rewritten, every existing
visit is neither Moved nor Cancelled after the step, and an `INSERT` by the previous release,
which names neither column, stores a visit that is neither. The default is a constant, never a
value the database evaluates from its clock (ADR-0002-C13). Planned and Held stay derived from
`ends_at` at read time: no column holds them. Lock and statement timeouts come from `migrate`
(ADR-0004 addendum 2026-10-29), never from here.

ADR-0005 classification (ADR-0005-C1):
- `visit.moved`, `visit.cancelled`: PD-C4 (the visit's state and flags).
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0011"
down_revision: str | None = "0010"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "visit", sa.Column("moved", sa.Boolean(), nullable=False, server_default=sa.false())
    )
    op.add_column(
        "visit", sa.Column("cancelled", sa.Boolean(), nullable=False, server_default=sa.false())
    )


def downgrade() -> None:
    op.drop_column("visit", "cancelled")
    op.drop_column("visit", "moved")
