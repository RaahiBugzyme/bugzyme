"""Merge heads

Revision ID: d718cdb4c386
Revises: 3d9e71b4c2a6, add_mvp_user_columns_and_tables
Create Date: 2026-11-30 12:01:21.011202

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'd718cdb4c386'
down_revision: Union[str, Sequence[str], None] = ('3d9e71b4c2a6', 'add_mvp_user_columns_and_tables')
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    pass


def downgrade() -> None:
    """Downgrade schema."""
    pass
