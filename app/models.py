from datetime import datetime

from sqlalchemy import (
    Boolean,
    Column,
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    text,
    UniqueConstraint,
)
from sqlalchemy.orm import relationship

from pgvector.sqlalchemy import Vector

from .database import Base


class User(Base):
    __tablename__ = "users"

    id = Column(
        Integer,
        primary_key=True,
        index=True
    )

    username = Column(
        String(30),
        unique=True,
        index=True,
        nullable=False
    )

    email = Column(
        String(254),
        unique=True,
        index=True,
        nullable=False
    )

    phone_number = Column(
        String(20),
        unique=True,
        index=True,
        nullable=True
    )

    hashed_password = Column(
        String,
        nullable=False
    )

    is_online = Column(
        Boolean,
        default=False,
        nullable=False
    )

    last_seen = Column(
        DateTime,
        nullable=True
    )

    full_name = Column(
        String(80),
        nullable=True
    )

    bio = Column(
        Text,
        nullable=True
    )

    activity_status_enabled = Column(
        Boolean,
        default=True,
        nullable=False,
        server_default=text("true"),
    )

    # Personal AI memory is opt-in and private to this account.
    ai_memory_enabled = Column(Boolean, nullable=False, default=False, server_default=text("false"))
    ai_memory_processed_through_message_id = Column(Integer, nullable=True)

    # Email verification
    email_verified = Column(Boolean, nullable=False, default=False, server_default=text("false"))

    # Push notification token
    push_token = Column(String(500), nullable=True)

    # Account deactivation
    is_deactivated = Column(Boolean, nullable=False, default=False, server_default=text("false"))
    deactivated_at = Column(DateTime, nullable=True)

    chats_as_user1 = relationship(
        "Chat",
        foreign_keys="Chat.user1_id",
        back_populates="user1",
    )

    chats_as_user2 = relationship(
        "Chat",
        foreign_keys="Chat.user2_id",
        back_populates="user2",
    )

    sent_messages = relationship(
        "Message",
        foreign_keys="Message.sender_id",
        back_populates="sender",
    )

    # -----------------------------------------------------------------
    #  One‑to‑one dating profile – added inside the User class body
    # -----------------------------------------------------------------
    dating_profile = relationship(
        "DatingProfile", back_populates="user", uselist=False
    )


class Chat(Base):
    __tablename__ = "chats"

    __table_args__ = (
        UniqueConstraint(
            "user1_id",
            "user2_id",
            name="uq_chat_users"
        ),

        Index(
            "ix_chats_user1",
            "user1_id"
        ),

        Index(
            "ix_chats_user2",
            "user2_id"
        ),
    )

    id = Column(
        Integer,
        primary_key=True,
        index=True
    )

    user1_id = Column(
        Integer,
        ForeignKey("users.id"),
        nullable=False
    )

    user2_id = Column(
        Integer,
        ForeignKey("users.id"),
        nullable=False
    )

    # ========================================
    # Per-user conversation deletion
    # ========================================

    deleted_by_user1 = Column(
        Boolean,
        default=False,
        nullable=False
    )

    deleted_by_user2 = Column(
        Boolean,
        default=False,
        nullable=False
    )

    # ========================================
    # Per-user notification mute preferences
    # ========================================

    notification_muted_by_user1 = Column(
        Boolean,
        default=False,
        nullable=False,
    )

    notification_muted_by_user2 = Column(
        Boolean,
        default=False,
        nullable=False,
    )

    # ========================================
    # Relationships
    # ========================================

    user1 = relationship(
        "User",
        foreign_keys=[user1_id],
        back_populates="chats_as_user1",
    )

    user2 = relationship(
        "User",
        foreign_keys=[user2_id],
        back_populates="chats_as_user2",
    )

    messages = relationship(
        "Message",
        back_populates="chat",
        cascade="all, delete-orphan",
    )


class Message(Base):
    __tablename__ = "messages"

    __table_args__ = (
        Index(
            "ix_messages_chat_id_id",
            "chat_id",
            "id"
        ),

        Index(
            "ix_messages_unread",
            "chat_id",
            "sender_id",
            "is_read"
        ),

        Index(
            "ix_messages_undelivered",
            "chat_id",
            "sender_id",
            "is_delivered"
        ),
    )

    id = Column(
        Integer,
        primary_key=True,
        index=True
    )

    chat_id = Column(
        Integer,
        ForeignKey("chats.id"),
        nullable=False,
        index=True
    )

    sender_id = Column(
        Integer,
        ForeignKey("users.id"),
        nullable=False,
        index=True
    )

    content = Column(
        String(2000),
        nullable=True
    )

    created_at = Column(
        DateTime,
        default=datetime.utcnow,
        nullable=False
    )

    is_delivered = Column(
        Boolean,
        default=False,
        nullable=False
    )

    is_read = Column(
        Boolean,
        default=False,
        nullable=False
    )

    read_at = Column(
        DateTime,
        nullable=True
    )

    # ========================================
    # Delete message support
    # ========================================

    is_deleted = Column(
        Boolean,
        default=False,
        nullable=False
    )

    deleted_at = Column(
        DateTime,
        nullable=True
    )

    # ========================================
    # Reply support
    # ========================================

    reply_to_id = Column(
        Integer,
        ForeignKey("messages.id"),
        nullable=True,
        index=True
    )

    # ========================================
    # Voice message support
    # ========================================

    message_type = Column(
        String(20),
        default="text",
        nullable=False
    )

    audio_url = Column(
        String(500),
        nullable=True
    )

    audio_duration = Column(
        Integer,
        nullable=True
    )

    audio_mime_type = Column(
        String(100),
        nullable=True
    )

    # Photo and document attachment metadata. The file itself is stored
    # outside the public uploads directory and addressed by a generated key.
    attachment_storage_key = Column(
        String(64),
        nullable=True
    )

    attachment_name = Column(
        String(255),
        nullable=True
    )

    attachment_mime_type = Column(
        String(100),
        nullable=True
    )

    attachment_size_bytes = Column(
        Integer,
        nullable=True
    )

    reaction_revision = Column(
        Integer,
        nullable=False,
        default=0,
        server_default=text("0"),
    )

    # ========================================
    # Relationships
    # ========================================

    chat = relationship(
        "Chat",
        back_populates="messages"
    )

    sender = relationship(
        "User",
        foreign_keys=[sender_id],
        back_populates="sent_messages"
    )

    reply_to = relationship(
        "Message",
        remote_side=[id],
        foreign_keys=[reply_to_id],
        backref="replies"
    )

    reactions = relationship(
        "MessageReaction",
        back_populates="message",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )


class MessageReaction(Base):
    __tablename__ = "message_reactions"

    __table_args__ = (
        UniqueConstraint(
            "message_id",
            "user_id",
            name="uq_message_reaction_user",
        ),
        CheckConstraint(
            "reaction IN ('❤️', '😂', '👍', '🔥', '😮', '😢')",
            name="ck_message_reaction_allowed",
        ),
    )

    id = Column(Integer, primary_key=True)
    message_id = Column(
        Integer,
        ForeignKey("messages.id", ondelete="CASCADE"),
        nullable=False,
    )
    user_id = Column(
        Integer,
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
    )
    reaction = Column(String(16), nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)

    message = relationship("Message", back_populates="reactions")


class UserMemory(Base):
    __tablename__ = "user_memories"

    __table_args__ = (
        Index("ix_user_memories_user_id", "user_id"),
        Index("ix_user_memories_user_type", "user_id", "memory_type"),
    )

    id = Column(Integer, primary_key=True, index=True)

    user_id = Column(
        Integer,
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
    )

    memory_text = Column(Text, nullable=False)

    memory_type = Column(
        String(30),
        nullable=False,
        default="general",
    )

    confidence = Column(
        Float,
        nullable=False,
        default=0.8,
    )

    source_message_id = Column(
        Integer,
        ForeignKey("messages.id", ondelete="SET NULL"),
        nullable=True,
    )

    # 384-dimensional multilingual embedding
    embedding = Column(Vector(384), nullable=True)

    created_at = Column(
        DateTime,
        default=datetime.utcnow,
        nullable=False,
    )


class DeathZoneConversationState(Base):
    """Current conversation episode state used to deduplicate notifications."""

    __tablename__ = "death_zone_conversation_states"

    chat_id = Column(Integer, ForeignKey("chats.id", ondelete="CASCADE"), primary_key=True)
    active = Column(Boolean, nullable=False, default=False, server_default=text("false"))
    target_user_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    last_message_id = Column(Integer, nullable=True)
    updated_at = Column(DateTime, nullable=False, default=datetime.utcnow, onupdate=datetime.utcnow)


class DeathZoneNotification(Base):
    """A chat-specific, target-user-only AI suggestion notification."""

    __tablename__ = "death_zone_notifications"
    __table_args__ = (
        UniqueConstraint("chat_id", "user_id", "event_key", name="uq_death_zone_user_event"),
        Index("ix_death_zone_user_state", "user_id", "status", "expires_at"),
        Index("ix_death_zone_chat_event", "chat_id", "event_key"),
    )

    id = Column(Integer, primary_key=True)
    chat_id = Column(Integer, ForeignKey("chats.id", ondelete="CASCADE"), nullable=False)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    event_key = Column(String(100), nullable=False)
    trigger_message_id = Column(Integer, ForeignKey("messages.id", ondelete="SET NULL"), nullable=True)
    status = Column(String(20), nullable=False, default="generating", server_default="generating")
    suggestions_json = Column(Text, nullable=True)
    death_zone_json = Column(Text, nullable=True)
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)
    viewed_at = Column(DateTime, nullable=True)
    expires_at = Column(DateTime, nullable=True)


class AIRecoveryIntervention(Base):
    """One bounded recovery episode owned by its target user and chat."""
    __tablename__ = "ai_recovery_interventions"
    __table_args__ = (
        UniqueConstraint("chat_id", "user_id", "trigger_message_id", name="uq_ai_recovery_trigger"),
        Index("ix_ai_recovery_chat_user", "chat_id", "user_id", "created_at"),
    )
    id = Column(Integer, primary_key=True)
    chat_id = Column(Integer, ForeignKey("chats.id", ondelete="CASCADE"), nullable=False)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    trigger_message_id = Column(Integer, ForeignKey("messages.id", ondelete="SET NULL"), nullable=True)
    recovery_reason = Column(String(80), nullable=False)
    strategy = Column(String(60), nullable=False)
    prompt_version = Column(String(40), nullable=False)
    status = Column(String(20), nullable=False, default="generated", server_default="generated")
    outcome_json = Column(Text, nullable=True)
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)
    evaluated_at = Column(DateTime, nullable=True)


class AISuggestionRecord(Base):
    """Private suggestion metadata; text stays in existing notification/API flow."""
    __tablename__ = "ai_suggestion_records"
    __table_args__ = (
        Index("ix_ai_suggestion_chat_user", "chat_id", "user_id", "created_at"),
    )
    id = Column(Integer, primary_key=True)
    intervention_id = Column(Integer, ForeignKey("ai_recovery_interventions.id", ondelete="SET NULL"), nullable=True)
    chat_id = Column(Integer, ForeignKey("chats.id", ondelete="CASCADE"), nullable=False)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    suggestion_hash = Column(String(64), nullable=False)
    strategy = Column(String(60), nullable=False)
    prompt_version = Column(String(40), nullable=False)
    model_id = Column(String(100), nullable=False)
    validation_passed = Column(Boolean, nullable=False, default=True, server_default=text("true"))
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)


class Interaction(Base):
    """Dating interaction records: LIKE, PASS, SUPER_LIKE.

    Stores sender, receiver, interaction type and timestamp.
    Handles repeated and updated interactions safely with unique constraints.
    """
    __tablename__ = "interactions"
    __table_args__ = (
        UniqueConstraint(
            "sender_id", "receiver_id", "interaction_type",
            name="uq_interaction_sender_receiver_type"
        ),
        Index("ix_interactions_sender", "sender_id"),
        Index("ix_interactions_receiver", "receiver_id"),
        Index("ix_interactions_type", "interaction_type"),
        Index("ix_interactions_created", "created_at"),
    )
    id = Column(Integer, primary_key=True, index=True)
    sender_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    receiver_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    interaction_type = Column(String(20), nullable=False)
    # Valid types: LIKE, PASS, SUPER_LIKE
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)

# -----------------------------------------------------------------
#  DatingProfile – one‑to‑one with User, stores all dating‑specific data
# -----------------------------------------------------------------
class DatingProfile(Base):
    __tablename__ = "dating_profiles"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), unique=True, nullable=False)

    date_of_birth = Column(String, nullable=True)          # ISO date string
    sex = Column(String(20), nullable=False)               # m | f | nonbinary | other | prefer_not_to_say
    orientation = Column(String(20), nullable=False)       # straight | gay | bisexual
    full_name = Column(String(80), nullable=True)
    bio = Column(Text, nullable=True)

    # Career & education
    education = Column(String(120), nullable=True)
    job = Column(String(120), nullable=True)

    # Values & culture
    religion = Column(String(80), nullable=True)
    ethnicity = Column(String(80), nullable=True)

    # Lifestyle
    drinks = Column(String(50), nullable=True)
    drugs = Column(String(50), nullable=True)
    smokes = Column(String(50), nullable=True)
    diet = Column(String(50), nullable=True)

    # Family
    offspring = Column(String(80), nullable=True)
    pets = Column(String(80), nullable=True)

    # Physical attributes
    height = Column(Float, nullable=True)                 # inches
    body_type = Column(String(50), nullable=True)

    # Location
    city = Column(String(100), nullable=True)
    state = Column(String(100), nullable=True)
    country = Column(String(100), nullable=True)

    # Preference fields
    match_era_preference = Column(String(20), nullable=True)     # genz | zillenial | millennial
    target_gender_preference = Column(String(20), nullable=True) # male | female | …

    behavioral_personalization_enabled = Column(Boolean, default=False)

    # Verification flags
    is_face_verified = Column(Boolean, default=False)
    is_id_verified = Column(Boolean, default=False)
    verification_status = Column(String(20), nullable=False)   # unverified|pending|verified|rejected

    profile_completion_pct = Column(Integer, default=0)
    is_profile_public = Column(Boolean, default=False)

    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)
    updated_at = Column(DateTime, nullable=True, onupdate=datetime.utcnow)

    # bi‑directional relationship to User
    user = relationship("User", back_populates="dating_profile", uselist=False)

    # one‑to‑many photos
    photos = relationship("ProfilePhoto", order_by="ProfilePhoto.display_order", back_populates="profile")


# -----------------------------------------------------------------
#  ProfilePhoto – stores photo metadata (ownership + ordering)
# -----------------------------------------------------------------
class ProfilePhoto(Base):
    __tablename__ = "profile_photos"

    id = Column(Integer, primary_key=True, index=True)
    photo_url = Column(String, nullable=False)      # UUID‑based key or CDN URL
    is_primary = Column(Boolean, default=False)
    display_order = Column(Integer, default=0)

    dating_profile_id = Column(Integer, ForeignKey("dating_profiles.id", ondelete="CASCADE"), nullable=True)
    profile = relationship("DatingProfile", back_populates="photos")


# -----------------------------------------------------------------
#  Match – created on mutual like / superlike
# -----------------------------------------------------------------
class Match(Base):
    __tablename__ = "matches"

    id = Column(Integer, primary_key=True, index=True)
    chat_id = Column(Integer, ForeignKey("chats.id", ondelete="SET NULL"), nullable=True)
    user_a_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    user_b_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    matched_at = Column(DateTime, nullable=False, default=datetime.utcnow)
    status = Column(String(20), nullable=False, default="active")   # active | unmatched | blocked
    compatibility_score = Column(Integer, nullable=True)
    compatibility_score_status = Column(String(30), nullable=True)   # e.g. "legacy_placeholder"


# -----------------------------------------------------------------
#  VerificationRecord – face / id verification tracking
# -----------------------------------------------------------------
class VerificationRecord(Base):
    __tablename__ = "verification_records"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    verification_type = Column(String(10), nullable=False)   # "face" | "id"
    status = Column(String(20), nullable=False)              # pending | passed | failed | cancelled
    reviewed_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)
    attempt_count = Column(Integer, nullable=False, default=0)
    file_path = Column(String(500), nullable=True)           # Encrypted file storage path


# -----------------------------------------------------------------
#  Block – user blocks another user
# -----------------------------------------------------------------
class Block(Base):
    __tablename__ = "blocks"

    id = Column(Integer, primary_key=True, index=True)
    blocker_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    blocked_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)

    __table_args__ = (
        Index("ix_blocks_blocker_blocked", "blocker_id", "blocked_id", unique=True),
    )


# -----------------------------------------------------------------
#  Report – user reports another user or content
# -----------------------------------------------------------------
class Report(Base):
    __tablename__ = "reports"

    id = Column(Integer, primary_key=True, index=True)
    reporter_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    reported_user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=True)
    reported_message_id = Column(Integer, ForeignKey("messages.id", ondelete="SET NULL"), nullable=True)
    reason = Column(String(200), nullable=False)
    description = Column(Text, nullable=True)
    status = Column(String(20), nullable=False, default="open")   # open | reviewed | dismissed | actioned
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)
    reviewed_at = Column(DateTime, nullable=True)
    reviewed_by = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)


# -----------------------------------------------------------------
#  EmailVerificationToken – email verification flow
# -----------------------------------------------------------------
class EmailVerificationToken(Base):
    __tablename__ = "email_verification_tokens"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    token = Column(String(128), unique=True, index=True, nullable=False)
    expires_at = Column(DateTime, nullable=False)
    used = Column(Boolean, nullable=False, default=False, server_default=text("false"))
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)
