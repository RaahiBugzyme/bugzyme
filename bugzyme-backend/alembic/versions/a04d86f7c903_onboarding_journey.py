"""Server-saved post-registration journey, moderation and scoped connections."""
from alembic import op
import sqlalchemy as sa

revision = "a04d86f7c903"
down_revision = "e82b64d5a701"
branch_labels = None
depends_on = None


def user(name, **kw):
    return sa.Column(name, sa.Integer(), sa.ForeignKey("users.id", ondelete=kw.pop("ondelete", "CASCADE")), **kw)


def upgrade():
    op.create_table("verification_evidence_assets", sa.Column("evidence_key", sa.String(32), primary_key=True), user("user_id", nullable=False), sa.Column("encrypted_content", sa.LargeBinary(), nullable=False))
    op.create_table("journey_states", user("user_id", primary_key=True),
        sa.Column("data", sa.JSON(), nullable=False), sa.Column("completed", sa.JSON(), nullable=False),
        sa.Column("step", sa.String(30), nullable=False), sa.Column("revision", sa.Integer(), nullable=False),
        sa.Column("published", sa.Boolean(), nullable=False), sa.Column("paused", sa.Boolean(), nullable=False),
        sa.Column("assured_dob", sa.Date()), sa.Column("verification_id", sa.Integer(), sa.ForeignKey("user_verifications.id", ondelete="SET NULL")),
        sa.Column("safety_state", sa.String(20), nullable=False), sa.Column("content_status", sa.String(20), nullable=False),
        sa.Column("review_reason", sa.String(500)), user("reviewer_id", ondelete="SET NULL"),
        sa.Column("reviewed_at", sa.DateTime()), sa.Column("last_active_at", sa.DateTime()))
    op.create_index("ix_journey_discovery", "journey_states", ["published", "paused", "safety_state", "last_active_at"])
    op.create_table("journey_photo_reviews", sa.Column("photo_id", sa.Integer(), sa.ForeignKey("profile_photos.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("status", sa.String(20), nullable=False), sa.Column("reason", sa.String(500)),
        user("reviewer_id", ondelete="SET NULL"), sa.Column("reviewed_at", sa.DateTime()))
    op.create_table("journey_events", sa.Column("id", sa.String(80), primary_key=True), user("user_id", nullable=False), user("candidate_id"),
        sa.Column("purpose", sa.String(24)), sa.Column("priority", sa.Integer(), nullable=False), sa.Column("action", sa.String(40), nullable=False),
        sa.Column("details", sa.JSON(), nullable=False), sa.Column("created_at", sa.DateTime(), nullable=False))
    op.create_index("ix_journey_events_user_id", "journey_events", ["user_id"])
    op.create_index("ix_journey_event_scope", "journey_events", ["user_id", "purpose", "candidate_id", "created_at"])
    op.create_table("journey_connections", sa.Column("id", sa.Integer(), primary_key=True), user("first_id", nullable=False), user("second_id", nullable=False),
        user("requester_id", nullable=False), sa.Column("purpose", sa.String(24), nullable=False), sa.Column("status", sa.String(20), nullable=False),
        sa.Column("discovery_purpose", sa.String(24), nullable=False), sa.Column("priority", sa.Integer(), nullable=False),
        sa.Column("super_like", sa.Boolean(), nullable=False), sa.Column("opening_message_sent", sa.Boolean(), nullable=False),
        sa.Column("request_key", sa.String(80), nullable=False, unique=True), sa.Column("chat_id", sa.Integer(), sa.ForeignKey("chats.id", ondelete="SET NULL")),
        sa.Column("created_at", sa.DateTime(), nullable=False), sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.UniqueConstraint("first_id", "second_id", "purpose", name="uq_journey_connection_scope"))
    op.create_table("journey_entitlements", user("user_id", primary_key=True), sa.Column("expires_at", sa.DateTime(), nullable=False), sa.Column("provider_reference", sa.String(120), nullable=False))


def downgrade():
    for table in ("journey_entitlements", "journey_connections", "journey_events", "journey_photo_reviews", "journey_states", "verification_evidence_assets"):
        op.drop_table(table)
