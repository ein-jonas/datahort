"""Add per-origin permissions and app storage quotas."""

import json
import uuid
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "20260810_06"
down_revision: str | None = "20260810_05"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.alter_column(
        "app_grants",
        "max_file_size",
        new_column_name="max_storage_bytes",
        existing_type=sa.BigInteger(),
        existing_nullable=True,
    )
    op.create_table(
        "grant_origins",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column(
            "grant_id",
            sa.String(36),
            sa.ForeignKey("app_grants.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("origin", sa.String(2048), nullable=False),
        sa.Column("scopes", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.UniqueConstraint("grant_id", "origin", name="uq_grant_origins_grant_origin"),
    )
    op.create_index("ix_grant_origins_grant_id", "grant_origins", ["grant_id"])

    connection = op.get_bind()
    grants = connection.execute(
        sa.text("SELECT id, scopes, allowed_origins FROM app_grants")
    ).mappings()
    for grant in grants:
        scopes = _json_value(grant["scopes"])
        for origin in _json_value(grant["allowed_origins"]):
            connection.execute(
                sa.text(
                    """
                    INSERT INTO grant_origins (id, grant_id, origin, scopes)
                    VALUES (:id, :grant_id, :origin, :scopes)
                    """
                ),
                {
                    "id": str(uuid.uuid4()),
                    "grant_id": grant["id"],
                    "origin": origin,
                    "scopes": json.dumps(scopes),
                },
            )
    op.drop_column("app_grants", "allowed_origins")


def downgrade() -> None:
    op.add_column(
        "app_grants",
        sa.Column("allowed_origins", sa.JSON(), nullable=False, server_default="[]"),
    )
    connection = op.get_bind()
    grant_ids = connection.execute(sa.text("SELECT id FROM app_grants")).scalars()
    for grant_id in grant_ids:
        origins = list(
            connection.execute(
                sa.text(
                    "SELECT origin FROM grant_origins WHERE grant_id = :grant_id ORDER BY origin"
                ),
                {"grant_id": grant_id},
            ).scalars()
        )
        connection.execute(
            sa.text("UPDATE app_grants SET allowed_origins = :origins WHERE id = :grant_id"),
            {"origins": json.dumps(origins), "grant_id": grant_id},
        )
    op.drop_table("grant_origins")
    op.alter_column(
        "app_grants",
        "max_storage_bytes",
        new_column_name="max_file_size",
        existing_type=sa.BigInteger(),
        existing_nullable=True,
    )


def _json_value(value: object) -> list[str]:
    if value is None:
        return []
    if isinstance(value, str):
        return list(json.loads(value))
    return list(value)
