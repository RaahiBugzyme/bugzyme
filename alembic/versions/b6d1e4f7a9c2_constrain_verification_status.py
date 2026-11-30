"""constrain verification records to the four API status values

Revision ID: b6d1e4f7a9c2
Revises: f4a7c1e9d2b8
Create Date: 2026-11-30

The verification API exposes exactly pending/passed/failed/cancelled. Enforce
that vocabulary in the database as well so no code path can persist a status
the frontend cannot represent. Existing unexpected values abort the upgrade
instead of being silently rewritten.
"""

from alembic import op
from sqlalchemy import inspect, text


revision = "b6d1e4f7a9c2"
down_revision = "f4a7c1e9d2b8"
branch_labels = None
depends_on = None


_CONSTRAINT_NAME = "ck_user_verifications_status_valid"
_CONSTRAINT_SQL = "status IN ('pending', 'passed', 'failed', 'cancelled')"


def _has_constraint(bind, name: str) -> bool:
    return any(
        constraint.get("name") == name
        for constraint in inspect(bind).get_check_constraints("user_verifications")
    )


def upgrade() -> None:
    bind = op.get_bind()
    unexpected = bind.execute(text("""
        SELECT 1
        FROM user_verifications
        WHERE status IS NULL
           OR status NOT IN ('pending', 'passed', 'failed', 'cancelled')
        LIMIT 1
    """)).first()
    if unexpected is not None:
        raise RuntimeError(
            "Unexpected user_verifications.status value prevents status constraint creation"
        )
    if not _has_constraint(bind, _CONSTRAINT_NAME):
        op.create_check_constraint(
            _CONSTRAINT_NAME,
            "user_verifications",
            _CONSTRAINT_SQL,
        )


def downgrade() -> None:
    if _has_constraint(op.get_bind(), _CONSTRAINT_NAME):
        op.drop_constraint(_CONSTRAINT_NAME, "user_verifications", type_="check")
