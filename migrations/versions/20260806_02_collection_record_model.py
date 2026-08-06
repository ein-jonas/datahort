"""Adopt the collection and record attribute model."""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "20260806_02"
down_revision: str | None = "20260805_01"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("collections", sa.Column("slug", sa.String(100), nullable=True))
    op.add_column("collections", sa.Column("type", sa.String(100), nullable=True))
    op.add_column("collections", sa.Column("attributes", sa.JSON(), nullable=True))
    op.execute(
        "UPDATE collections "
        "SET slug = name, type = 'collection', attributes = JSON_OBJECT()"
    )
    op.alter_column("collections", "slug", existing_type=sa.String(100), nullable=False)
    op.alter_column("collections", "type", existing_type=sa.String(100), nullable=False)
    op.alter_column("collections", "attributes", existing_type=sa.JSON(), nullable=False)
    op.create_unique_constraint("uq_collections_app_slug", "collections", ["app_id", "slug"])
    op.drop_constraint("uq_collections_app_name", "collections", type_="unique")
    op.drop_column("collections", "schema_data")
    op.drop_column("collections", "name")

    op.add_column("records", sa.Column("slug", sa.String(100), nullable=True))
    op.add_column("records", sa.Column("attributes", sa.JSON(), nullable=True))
    op.execute("UPDATE records SET attributes = data")
    op.alter_column("records", "attributes", existing_type=sa.JSON(), nullable=False)
    op.drop_index("ix_records_owner_key", table_name="records")
    op.create_unique_constraint(
        "uq_records_collection_slug", "records", ["collection_id", "slug"]
    )
    op.drop_column("records", "key")
    op.drop_column("records", "data")


def downgrade() -> None:
    op.add_column("records", sa.Column("key", sa.String(255), nullable=True))
    op.add_column("records", sa.Column("data", sa.JSON(), nullable=True))
    op.execute("UPDATE records SET `key` = slug, data = attributes")
    op.alter_column("records", "data", existing_type=sa.JSON(), nullable=False)
    op.drop_constraint("uq_records_collection_slug", "records", type_="unique")
    op.create_index("ix_records_owner_key", "records", ["owner_id", "key"])
    op.drop_column("records", "attributes")
    op.drop_column("records", "slug")

    op.add_column("collections", sa.Column("name", sa.String(100), nullable=True))
    op.add_column("collections", sa.Column("schema_data", sa.JSON(), nullable=True))
    op.execute("UPDATE collections SET name = slug")
    op.alter_column("collections", "name", existing_type=sa.String(100), nullable=False)
    op.create_unique_constraint("uq_collections_app_name", "collections", ["app_id", "name"])
    op.drop_constraint("uq_collections_app_slug", "collections", type_="unique")
    op.drop_column("collections", "attributes")
    op.drop_column("collections", "type")
    op.drop_column("collections", "slug")
