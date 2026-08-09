"""Add admin roles and per-session CSRF tokens."""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "20260809_04"
down_revision: str | None = "20260809_03"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "users",
        sa.Column("is_admin", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    op.add_column(
        "user_sessions", sa.Column("csrf_token_hash", sa.String(64), nullable=True)
    )


def downgrade() -> None:
    op.drop_column("user_sessions", "csrf_token_hash")
    op.drop_column("users", "is_admin")
