"""The client address a login start is counted under (EKO-2-05; expand only: one column, one index).

Revision ID: 0019
Revises: 0018
Create Date: 2026-12-23

`login_transaction.client_key` holds a keyed digest of the client address each login start came
from, so that one address can hold only part of the open-transaction cap (#170, Security Auditor
B-03 of EKO-2-01). The column is nullable and has no default: existing rows and a start with no
known address keep null, and the previous release, which never names the column, inserts and reads
on this schema unchanged (ADR-0004 *Expand -> deploy -> contract*). The index serves the count of
one address's transactions created after an instant. Lock and statement timeouts come from
`migrate` (ADR-0004 addendum 2026-10-29), never from here.

ADR-0005 classification (ADR-0005-C1):
- `login_transaction.client_key`: PD-S2 (a value derived from a client IP address, the category
  of Keycloak's session addresses), as the EKO-2-05 ADR-0005 addendum draft extends the category;
  HMAC-SHA256 under a key derived from the session key, never the address itself, and deleted with
  its row (`LOGIN_TRANSACTION_RETENTION`, one hour from creation).
No other column changes; no column holds an address, a token or a name.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0019"
down_revision: str | None = "0018"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "login_transaction", sa.Column("client_key", sa.Text(collation="C"), nullable=True)
    )
    op.create_index(
        op.f("ix_login_transaction_client_key"),
        "login_transaction",
        ["client_key", "created_at"],
    )


def downgrade() -> None:
    op.drop_index(op.f("ix_login_transaction_client_key"), table_name="login_transaction")
    op.drop_column("login_transaction", "client_key")
