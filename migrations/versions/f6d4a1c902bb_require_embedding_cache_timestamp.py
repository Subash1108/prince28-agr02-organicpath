"""require embedding cache timestamp

Revision ID: f6d4a1c902bb
Revises: e51d2c6a77a1
Create Date: 2026-12-01
"""

from collections.abc import Sequence

from alembic import op

revision: str = "f6d4a1c902bb"
down_revision: str | None = "e51d2c6a77a1"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.alter_column("embedding_cache", "created_at", nullable=False)


def downgrade() -> None:
    op.alter_column("embedding_cache", "created_at", nullable=True)
