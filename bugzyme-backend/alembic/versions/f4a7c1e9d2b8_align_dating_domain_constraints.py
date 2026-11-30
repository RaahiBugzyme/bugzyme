"""align dating domain indexes and named uniqueness with ORM metadata

Revision ID: f4a7c1e9d2b8
Revises: c2f3a4e5b6c7
Create Date: 2026-11-30

The dating-domain bootstrap created uniqueness through column-level ``unique=True``
and omitted several ``index=True`` declarations. Application startup no longer
creates missing schema objects, so this migration brings a fully migrated database
into exact agreement with the current ORM metadata.
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy import inspect, text


revision = "f4a7c1e9d2b8"
down_revision = "c2f3a4e5b6c7"
branch_labels = None
depends_on = None


_INDEXES = (
    ("ix_matches_id", "matches", "id"),
    ("ix_profile_photos_id", "profile_photos", "id"),
    ("ix_profile_photos_profile_id", "profile_photos", "profile_id"),
    ("ix_swipes_id", "swipes", "id"),
    ("ix_user_blocks_id", "user_blocks", "id"),
    ("ix_user_profiles_id", "user_profiles", "id"),
    ("ix_user_reports_id", "user_reports", "id"),
    ("ix_user_verifications_id", "user_verifications", "id"),
)


def _has_index(bind, table: str, name: str, column: str) -> bool:
    for index in inspect(bind).get_indexes(table):
        if index.get("column_names") == [column] and index.get("name") == name:
            return True
    return False


def _has_unique_constraint(bind, table: str, name: str, column: str) -> bool:
    for constraint in inspect(bind).get_unique_constraints(table):
        if (
            constraint.get("name") == name
            and constraint.get("column_names") == [column]
        ):
            return True
    return False


def upgrade() -> None:
    bind = op.get_bind()

    for name, table, column in _INDEXES:
        if not _has_index(bind, table, name, column):
            op.create_index(name, table, [column], unique=False)

    if not _has_unique_constraint(bind, "user_profiles", "uq_user_profile", "user_id"):
        duplicate = bind.execute(text("""
            SELECT 1
            FROM user_profiles
            GROUP BY user_id
            HAVING COUNT(*) > 1
            LIMIT 1
        """)).first()
        if duplicate is not None:
            raise RuntimeError(
                "Duplicate user_profiles.user_id values prevent creation of uq_user_profile"
            )
        op.create_unique_constraint("uq_user_profile", "user_profiles", ["user_id"])


def downgrade() -> None:
    bind = op.get_bind()

    if _has_unique_constraint(bind, "user_profiles", "uq_user_profile", "user_id"):
        op.drop_constraint("uq_user_profile", "user_profiles", type_="unique")

    for name, table, column in reversed(_INDEXES):
        if _has_index(bind, table, name, column):
            op.drop_index(name, table_name=table)
