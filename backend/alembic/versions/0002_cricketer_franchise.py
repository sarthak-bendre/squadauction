"""cricketer franchise, overseas flag and active flag

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-06
"""

from alembic import op
import sqlalchemy as sa

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("cricketers", sa.Column("franchise", sa.String(length=12), server_default="", nullable=False))
    op.add_column("cricketers", sa.Column("overseas", sa.Boolean(), server_default="0", nullable=False))
    op.add_column("cricketers", sa.Column("active", sa.Boolean(), server_default="1", nullable=False))


def downgrade() -> None:
    op.drop_column("cricketers", "active")
    op.drop_column("cricketers", "overseas")
    op.drop_column("cricketers", "franchise")
