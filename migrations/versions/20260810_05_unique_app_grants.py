"""Keep one reusable grant per owner and app."""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "20260810_05"
down_revision: str | None = "20260809_04"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute(
        """
        DELETE duplicate
        FROM app_grants AS duplicate
        INNER JOIN app_grants AS keep
          ON duplicate.owner_id = keep.owner_id
         AND duplicate.app_id = keep.app_id
         AND (
              duplicate.created_at > keep.created_at
              OR (duplicate.created_at = keep.created_at AND duplicate.id > keep.id)
         )
        """
    )
    op.create_unique_constraint(
        "uq_app_grants_owner_app", "app_grants", ["owner_id", "app_id"]
    )


def downgrade() -> None:
    indexes = {index["name"] for index in sa.inspect(op.get_bind()).get_indexes("app_grants")}
    if "ix_app_grants_owner_id" not in indexes:
        op.create_index("ix_app_grants_owner_id", "app_grants", ["owner_id"])
    op.drop_constraint("uq_app_grants_owner_app", "app_grants", type_="unique")
