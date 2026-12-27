
from datetime import datetime, timezone
from uuid import uuid4

from sqlalchemy import (
    String,
    Integer,
    Boolean,
    DateTime,
    ForeignKey,
    UniqueConstraint,
    Index,
    Numeric,
    Text,
    JSON,
    CheckConstraint
)

from sqlalchemy.orm import Mapped, mapped_column

from app.db.database import Base


def generate_id():
    return str(uuid4())


def utc_now():
    return datetime.now(timezone.utc)


# --------------------------------------------------
# 1. BRAND
# --------------------------------------------------

class Brand(Base):

    __tablename__ = "brands"

    id: Mapped[str] = mapped_column(
        String(36),
        primary_key=True,
        default=generate_id
    )

    name: Mapped[str] = mapped_column(
        String(150),
        unique=True,
        nullable=False,
        index=True
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
        nullable=False
    )


# --------------------------------------------------
# 2. BRAND CONFIG
# --------------------------------------------------

class BrandConfig(Base):

    __tablename__ = "brand_configs"

    brand_id: Mapped[str] = mapped_column(
        ForeignKey("brands.id", ondelete="RESTRICT"),
        primary_key=True
    )

    tone: Mapped[str] = mapped_column(
        String(50),
        default="warm_casual",
        nullable=False
    )

    allowed_actions: Mapped[list] = mapped_column(
        JSON,
        default=lambda: [
            "reattempt",
            "address_update",
            "prepaid",
            "rto"
        ],
        nullable=False
    )

    languages: Mapped[list] = mapped_column(
        JSON,
        default=lambda: [
            "en", "hi", "hinglish", "ta"
        ],
        nullable=False
    )

    reminder_delay_minutes: Mapped[int] = mapped_column(
        Integer,
        default=180,
        nullable=False
    )

    voice_fallback_enabled: Mapped[bool] = mapped_column(
        Boolean,
        default=False,
        nullable=False
    )


# --------------------------------------------------
# 3. SHIPMENT
# --------------------------------------------------

class Shipment(Base):

    __tablename__ = "shipments"

    awb: Mapped[str] = mapped_column(
        String(100),
        primary_key=True
    )

    brand_id: Mapped[str | None] = mapped_column(
        ForeignKey("brands.id", ondelete="RESTRICT"),
        nullable=True,
        index=True
    )

    status: Mapped[str] = mapped_column(
        String(50),
        default="NDR_OPEN",
        nullable=False,
        index=True
    )

    payment_mode: Mapped[str] = mapped_column(
        String(30),
        default="cod",
        nullable=False
    )

    cod_amount: Mapped[float | None] = mapped_column(
        Numeric(10, 2),
        nullable=True
    )

    preferred_language: Mapped[str | None] = mapped_column(
        String(30),
        nullable=True
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
        nullable=False
    )

    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
        onupdate=utc_now,
        nullable=False
    )


# --------------------------------------------------
# 4. NDR
# --------------------------------------------------

class NDR(Base):

    __tablename__ = "ndrs"

    __table_args__ = (
        UniqueConstraint(
            "awb",
            "ndr_id",
            name="uq_ndr_awb_ndr_id"
        ),
    )

    id: Mapped[str] = mapped_column(
        String(36),
        primary_key=True,
        default=generate_id
    )

    awb: Mapped[str] = mapped_column(
        ForeignKey("shipments.awb", ondelete="RESTRICT"),
        nullable=False,
        index=True
    )

    ndr_id: Mapped[str] = mapped_column(
        String(100),
        nullable=False
    )

    reason_code: Mapped[str] = mapped_column(
        String(100),
        nullable=False,
        index=True
    )

    status: Mapped[str] = mapped_column(
        String(30),
        default="open",
        nullable=False,
        index=True
    )

    attempt_no: Mapped[int] = mapped_column(
        Integer,
        default=1,
        nullable=False
    )

    occurred_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
        nullable=False
    )


# --------------------------------------------------
# 5. CONVERSATION
# --------------------------------------------------

class Conversation(Base):

    __tablename__ = "conversations"

    id: Mapped[str] = mapped_column(
        String(36),
        primary_key=True,
        default=generate_id
    )

    awb: Mapped[str] = mapped_column(
        ForeignKey("shipments.awb", ondelete="RESTRICT"),
        nullable=False,
        index=True
    )

    state: Mapped[str] = mapped_column(
        String(50),
        default="INITIATED",
        nullable=False,
        index=True
    )

    owner_mode: Mapped[str] = mapped_column(
        String(20),
        default="AI",
        nullable=False
    )

    language: Mapped[str] = mapped_column(
        String(30),
        default="en",
        nullable=False
    )

    reminder_sent: Mapped[bool] = mapped_column(
        Boolean,
        default=False,
        nullable=False
    )

    opted_out: Mapped[bool] = mapped_column(
        Boolean,
        default=False,
        nullable=False
    )

    assigned_agent_id: Mapped[str | None] = mapped_column(
        String(100),
        nullable=True
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
        nullable=False
    )

    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
        onupdate=utc_now,
        nullable=False
    )
    reason_code: Mapped[str] = mapped_column(
    String(100),
    nullable=False,
    default="CUSTOMER_NOT_REACHABLE"
    )

    brand_id: Mapped[str | None] = mapped_column(
    ForeignKey("brands.id", ondelete="RESTRICT"),
    nullable=True,
    index=True
    )

    agent_state_ciphertext: Mapped[str | None] = mapped_column(
    Text,
    nullable=True
    )

    tms_api_key_ciphertext: Mapped[str | None] = mapped_column(
    Text,
    nullable=True
    )

    last_message_at: Mapped[datetime | None] = mapped_column(
    DateTime(timezone=True),
    nullable=True
    )


# --------------------------------------------------
# 6. MESSAGE
# --------------------------------------------------

class Message(Base):

    __tablename__ = "messages"

    id: Mapped[str] = mapped_column(
        String(36),
        primary_key=True,
        default=generate_id
    )

    conversation_id: Mapped[str] = mapped_column(
        ForeignKey(
            "conversations.id",
            ondelete="RESTRICT"
        ),
        nullable=False,
        index=True
    )

    direction: Mapped[str] = mapped_column(
        String(20),
        nullable=False
    )

    content_masked: Mapped[str] = mapped_column(
        Text,
        nullable=False
    )

    language: Mapped[str | None] = mapped_column(
        String(30),
        nullable=True
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
        nullable=False,
        index=True
    )


# --------------------------------------------------
# 7. SHIPMENT EVENT
# --------------------------------------------------

class ShipmentEvent(Base):

    __tablename__ = "shipment_events"

    id: Mapped[str] = mapped_column(
        String(36),
        primary_key=True,
        default=generate_id
    )

    awb: Mapped[str] = mapped_column(
        ForeignKey("shipments.awb", ondelete="RESTRICT"),
        nullable=False,
        index=True
    )

    conversation_id: Mapped[str | None] = mapped_column(
        ForeignKey(
            "conversations.id",
            ondelete="RESTRICT"
        ),
        nullable=True
    )

    event_type: Mapped[str] = mapped_column(
        String(100),
        nullable=False,
        index=True
    )

    actor: Mapped[str] = mapped_column(
        String(30),
        nullable=False
    )

    payload_masked: Mapped[dict] = mapped_column(
        JSON,
        default=dict,
        nullable=False
    )

    idempotency_key: Mapped[str | None] = mapped_column(
        String(255),
        nullable=True,
        index=True
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
        nullable=False,
        index=True
    )


# --------------------------------------------------
# 8. OUTBOUND WRITE
# --------------------------------------------------

class OutboundWrite(Base):

    __tablename__ = "outbound_writes"

    __table_args__ = (
        UniqueConstraint(
            "awb",
            "action_type",
            "confirmation_version",
            name="uq_outbound_logical_action"
        ),
        CheckConstraint(
            "confirmation_version >= 1",
            name="ck_confirmation_version_positive"
        ),
        CheckConstraint(
            "attempts >= 0",
            name="ck_outbound_attempts_nonnegative"
        ),
    )

    id: Mapped[str] = mapped_column(
        String(36),
        primary_key=True,
        default=generate_id
    )

    awb: Mapped[str] = mapped_column(
        ForeignKey("shipments.awb", ondelete="RESTRICT"),
        nullable=False,
        index=True
    )

    action_type: Mapped[str] = mapped_column(
        String(50),
        nullable=False
    )

    confirmation_version: Mapped[int] = mapped_column(
        Integer,
        nullable=False
    )

    idempotency_key: Mapped[str] = mapped_column(
        String(255),
        unique=True,
        nullable=False
    )

    # Sensitive normalized payload must be encrypted
    # before persistence. Never put raw addresses or
    # phone numbers in this field as plaintext.
    payload_ciphertext: Mapped[str] = mapped_column(
        Text,
        nullable=False
    )

    payload_masked: Mapped[dict] = mapped_column(
        JSON,
        default=dict,
        nullable=False
    )

    status: Mapped[str] = mapped_column(
        String(30),
        default="PENDING",
        nullable=False,
        index=True
    )

    attempts: Mapped[int] = mapped_column(
        Integer,
        default=0,
        nullable=False
    )

    last_error_code: Mapped[str | None] = mapped_column(
        String(100),
        nullable=True
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
        nullable=False
    )

    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
        onupdate=utc_now,
        nullable=False
    )


Index(
    "ix_shipment_events_awb_created",
    ShipmentEvent.awb,
    ShipmentEvent.created_at
)


# --------------------------------------------------
# 9. CUSTOMER SESSION
# --------------------------------------------------

class CustomerSession(Base):

    __tablename__ = "customer_sessions"

    id: Mapped[str] = mapped_column(
        String(36),
        primary_key=True,
        default=generate_id
    )

    conversation_id: Mapped[str] = mapped_column(
        ForeignKey("conversations.id", ondelete="RESTRICT"),
        nullable=False,
        index=True
    )

    token_hash: Mapped[str] = mapped_column(
        String(64),
        unique=True,
        nullable=False,
        index=True
    )

    revoked: Mapped[bool] = mapped_column(
        Boolean,
        default=False,
        nullable=False
    )

    expires_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
        nullable=False
    )


# --------------------------------------------------
# 10. REMINDER
# --------------------------------------------------

class Reminder(Base):

    __tablename__ = "reminders"

    __table_args__ = (
        UniqueConstraint(
            "conversation_id",
            name="uq_reminder_conversation"
        ),
    )

    id: Mapped[str] = mapped_column(
        String(36),
        primary_key=True,
        default=generate_id
    )

    conversation_id: Mapped[str] = mapped_column(
        ForeignKey("conversations.id", ondelete="RESTRICT"),
        nullable=False,
        index=True
    )

    awb: Mapped[str] = mapped_column(
        ForeignKey("shipments.awb", ondelete="RESTRICT"),
        nullable=False,
        index=True
    )

    sent_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
        nullable=False
    )
