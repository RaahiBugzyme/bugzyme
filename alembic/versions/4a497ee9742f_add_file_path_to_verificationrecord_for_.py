"""Add file_path to VerificationRecord for encrypted storage

Revision ID: 4a497ee9742f
Revises: d718cdb4c386
Create Date: 2026-11-30 12:02:29.963322

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = '4a497ee9742f'
down_revision: Union[str, Sequence[str], None] = 'd718cdb4c386'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column('verification_records', sa.Column('file_path', sa.String(length=500), nullable=True))


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column('verification_records', 'file_path')
