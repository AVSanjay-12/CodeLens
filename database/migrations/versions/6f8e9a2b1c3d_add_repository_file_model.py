"""add repository file model

Revision ID: 6f8e9a2b1c3d
Revises: 301fc3700990
Create Date: 2026-12-16

"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "6f8e9a2b1c3d"
down_revision: Union[str, Sequence[str], None] = "301fc3700990"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Create repository file storage."""

    op.create_table(
        "repository_files",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("repository_id", sa.UUID(), nullable=False),
        sa.Column("path", sa.String(length=2048), nullable=False),
        sa.Column("language", sa.String(length=64), nullable=False),
        sa.Column("size", sa.Integer(), nullable=False),
        sa.Column("hash", sa.String(length=64), nullable=False),
        sa.Column("last_indexed_commit", sa.String(length=64), nullable=False),
        sa.Column("metadata", sa.JSON(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "size >= 0",
            name="ck_repository_files_size_nonnegative",
        ),
        sa.ForeignKeyConstraint(
            ["repository_id"],
            ["repositories.id"],
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "repository_id",
            "path",
            name="uq_repository_files_repository_id_path",
        ),
    )


def downgrade() -> None:
    """Remove repository file storage."""

    op.drop_table("repository_files")
