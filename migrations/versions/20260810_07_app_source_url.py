"""Keep the source URL on apps independently from grants."""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "20260810_07"
down_revision: str | None = "20260810_06"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("apps", sa.Column("source_url", sa.String(2048), nullable=True))
    op.execute(
        """
        UPDATE apps
        INNER JOIN app_grants ON app_grants.app_id = apps.id
        SET apps.source_url = app_grants.app_url
        WHERE apps.source_url IS NULL
        """
    )


def downgrade() -> None:
    op.drop_column("apps", "source_url")
