"""add tap-only couple games (games, game_answers, game_preferences)

Revision ID: d4c8a1f6b2e7
Revises: b6d1e4f7a9c2
Create Date: 2026-12-02
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy import inspect


revision = "d4c8a1f6b2e7"
down_revision = "b6d1e4f7a9c2"
branch_labels = None
depends_on = None


def _table_names(bind) -> set[str]:
    return set(inspect(bind).get_table_names())


def upgrade() -> None:
    bind = op.get_bind()
    existing = _table_names(bind)

    if "game_preferences" not in existing:
        op.create_table(
            "game_preferences",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column(
                "user_id",
                sa.Integer(),
                sa.ForeignKey("users.id", ondelete="CASCADE"),
                nullable=False,
            ),
            sa.Column("invites_enabled", sa.Boolean(), nullable=False, server_default=sa.true()),
            sa.Column("sounds_enabled", sa.Boolean(), nullable=False, server_default=sa.true()),
            sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
            sa.Column("updated_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
            sa.UniqueConstraint("user_id", name="uq_game_preference_user"),
        )
        op.create_index("ix_game_preferences_id", "game_preferences", ["id"])

    if "games" not in existing:
        op.create_table(
            "games",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column(
                "match_id",
                sa.Integer(),
                sa.ForeignKey("matches.id", ondelete="CASCADE"),
                nullable=False,
            ),
            sa.Column(
                "chat_id",
                sa.Integer(),
                sa.ForeignKey("chats.id", ondelete="CASCADE"),
                nullable=False,
            ),
            sa.Column("game_type", sa.String(length=30), nullable=False),
            sa.Column("status", sa.String(length=20), nullable=False, server_default="active"),
            sa.Column(
                "created_by",
                sa.Integer(),
                sa.ForeignKey("users.id", ondelete="CASCADE"),
                nullable=False,
            ),
            sa.Column(
                "invited_user_id",
                sa.Integer(),
                sa.ForeignKey("users.id", ondelete="CASCADE"),
                nullable=False,
            ),
            sa.Column("question_ids", sa.JSON(), nullable=False),
            sa.Column("score", sa.Integer(), nullable=True),
            sa.Column("total", sa.Integer(), nullable=True),
            sa.Column("score_percent", sa.Integer(), nullable=True),
            sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
            sa.Column("expires_at", sa.DateTime(), nullable=False),
            sa.Column("completed_at", sa.DateTime(), nullable=True),
            sa.CheckConstraint(
                "game_type IN ('this_or_that', 'emoji_battle')",
                name="ck_games_type_valid",
            ),
            sa.CheckConstraint(
                "status IN ('active', 'completed', 'declined', 'expired')",
                name="ck_games_status_valid",
            ),
        )
        op.create_index("ix_games_id", "games", ["id"])
        op.create_index("ix_games_match_status", "games", ["match_id", "status"])
        op.create_index("ix_games_invited_status", "games", ["invited_user_id", "status"])
        op.create_index("ix_games_creator_status", "games", ["created_by", "status"])

    if "game_answers" not in existing:
        op.create_table(
            "game_answers",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column(
                "game_id",
                sa.Integer(),
                sa.ForeignKey("games.id", ondelete="CASCADE"),
                nullable=False,
            ),
            sa.Column(
                "user_id",
                sa.Integer(),
                sa.ForeignKey("users.id", ondelete="CASCADE"),
                nullable=False,
            ),
            sa.Column("question_id", sa.String(length=40), nullable=False),
            sa.Column("answer", sa.String(length=40), nullable=False),
            sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
            sa.UniqueConstraint("game_id", "user_id", "question_id", name="uq_game_answer"),
        )
        op.create_index("ix_game_answers_id", "game_answers", ["id"])
        op.create_index("ix_game_answers_game_user", "game_answers", ["game_id", "user_id"])


def downgrade() -> None:
    bind = op.get_bind()
    existing = _table_names(bind)
    if "game_answers" in existing:
        op.drop_table("game_answers")
    if "games" in existing:
        op.drop_table("games")
    if "game_preferences" in existing:
        op.drop_table("game_preferences")
