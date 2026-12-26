"""Add optional email verification timestamp without changing existing accounts.
Revision ID: d7a91f23b456
Revises: b6d1e4f7a9c2
"""
from alembic import op
import sqlalchemy as sa
revision = "d7a91f23b456"
down_revision = "b6d1e4f7a9c2"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("users", sa.Column("email_verified_at", sa.DateTime(), nullable=True))


def downgrade():
    op.drop_column("users", "email_verified_at")
