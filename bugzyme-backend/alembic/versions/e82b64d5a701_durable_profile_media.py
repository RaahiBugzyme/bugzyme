"""Persist profile images independently of the web server filesystem."""
from alembic import op
import sqlalchemy as sa

revision = "e82b64d5a701"
down_revision = "d7a91f23b456"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table("member_preferences",
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("details", sa.JSON(), nullable=False), sa.Column("preferences", sa.JSON(), nullable=False))
    op.create_table("board_games", sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("chat_id", sa.Integer(), sa.ForeignKey("chats.id", ondelete="CASCADE"), nullable=False),
        sa.Column("state", sa.JSON(), nullable=False))
    op.create_index("ix_board_games_chat_id", "board_games", ["chat_id"])
    op.create_table("community_memberships",
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("group_key", sa.String(40), primary_key=True))
    op.create_table("community_posts", sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("group_key", sa.String(40), nullable=False),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("body", sa.String(2000), nullable=False), sa.Column("created_at", sa.DateTime(), nullable=False))
    op.create_index("ix_community_posts_group_key", "community_posts", ["group_key"])
    op.create_table(
        "profile_photo_assets",
        sa.Column("photo_id", sa.Integer(), sa.ForeignKey("profile_photos.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("filename", sa.String(100), nullable=False, unique=True),
        sa.Column("mime_type", sa.String(40), nullable=False),
        sa.Column("content", sa.LargeBinary(), nullable=False),
    )


def downgrade():
    op.drop_table("profile_photo_assets")
    op.drop_table("community_posts")
    op.drop_table("community_memberships")
    op.drop_table("board_games")
    op.drop_table("member_preferences")
