
import pytest

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.db.models import (
    Brand,
    BrandConfig,
    Shipment,
    NDR,
    Conversation,
    Message,
    ShipmentEvent,
    OutboundWrite
)

from app.repositories.shipment_repository import (
    upsert_shipment,
    upsert_ndr,
    get_shipment
)

from app.repositories.conversation_repository import (
    create_conversation,
    add_message,
    get_messages
)

from app.repositories.event_repository import (
    append_event,
    get_shipment_timeline,
    create_outbound_write
)


def create_test_shipment(db):

    shipment = upsert_shipment(
        db,
        awb="TEST-AWB-001",
        status="NDR_OPEN",
        payment_mode="cod",
        cod_amount=899,
        preferred_language="en"
    )

    db.commit()

    return shipment


def test_create_brand(db_session):

    brand = Brand(name="Test Brand")

    db_session.add(brand)
    db_session.commit()

    result = db_session.scalar(
        select(Brand).where(
            Brand.name == "Test Brand"
        )
    )

    assert result is not None


def test_brand_configuration(db_session):

    brand = Brand(name="Config Brand")

    db_session.add(brand)
    db_session.flush()

    config = BrandConfig(
        brand_id=brand.id,
        tone="warm_casual",
        allowed_actions=["reattempt", "rto"],
        languages=["en", "hi"],
        reminder_delay_minutes=180
    )

    db_session.add(config)
    db_session.commit()

    assert config.voice_fallback_enabled is False
    assert "reattempt" in config.allowed_actions


def test_create_shipment(db_session):

    shipment = upsert_shipment(
        db_session,
        awb="AWB001",
        cod_amount=899,
        preferred_language="en"
    )

    db_session.commit()

    assert shipment.awb == "AWB001"
    assert shipment.payment_mode == "cod"


def test_upsert_shipment_does_not_duplicate(db_session):

    first = upsert_shipment(
        db_session,
        awb="AWB002",
        status="NDR_OPEN"
    )

    db_session.commit()

    second = upsert_shipment(
        db_session,
        awb="AWB002",
        status="NDR_CLOSED"
    )

    db_session.commit()

    assert first.awb == second.awb
    assert second.status == "NDR_CLOSED"

    assert db_session.query(Shipment).count() == 1


def test_create_ndr(db_session):

    create_test_shipment(db_session)

    ndr = upsert_ndr(
        db_session,
        awb="TEST-AWB-001",
        ndr_id="NDR001",
        reason_code="ADDRESS_ISSUE"
    )

    db_session.commit()

    assert ndr.ndr_id == "NDR001"


def test_ndr_duplicate_is_prevented(db_session):

    create_test_shipment(db_session)

    for _ in range(2):

        upsert_ndr(
            db_session,
            awb="TEST-AWB-001",
            ndr_id="NDR001",
            reason_code="ADDRESS_ISSUE"
        )

        db_session.commit()

    assert db_session.query(NDR).count() == 1


def test_create_conversation_and_message(db_session):

    create_test_shipment(db_session)

    conversation = create_conversation(
        db_session,
        awb="TEST-AWB-001",
        language="en"
    )

    db_session.flush()

    add_message(
        db_session,
        conversation_id=conversation.id,
        direction="INBOUND",
        content_masked="Tomorrow morning works",
        language="en"
    )

    db_session.commit()

    messages = get_messages(
        db_session,
        conversation.id
    )

    assert len(messages) == 1
    assert messages[0].direction == "INBOUND"


def test_event_timeline(db_session):

    create_test_shipment(db_session)

    append_event(
        db_session,
        awb="TEST-AWB-001",
        event_type="ndr.ingested",
        actor="system",
        payload_masked={"source": "tms"}
    )

    append_event(
        db_session,
        awb="TEST-AWB-001",
        event_type="msg.outbound",
        actor="ai_agent",
        payload_masked={"language": "en"}
    )

    db_session.commit()

    timeline = get_shipment_timeline(
        db_session,
        "TEST-AWB-001"
    )

    assert len(timeline) == 2
    assert timeline[0].event_type == "ndr.ingested"


def test_outbound_write_deduplication(db_session):

    create_test_shipment(db_session)

    first = create_outbound_write(
        db_session,
        awb="TEST-AWB-001",
        action_type="reattempt",
        confirmation_version=1,
        idempotency_key="stable-key-1",
        payload_ciphertext="encrypted-placeholder",
        payload_masked={
            "slot": "morning"
        }
    )

    db_session.commit()

    second = create_outbound_write(
        db_session,
        awb="TEST-AWB-001",
        action_type="reattempt",
        confirmation_version=1,
        idempotency_key="stable-key-1",
        payload_ciphertext="encrypted-placeholder",
        payload_masked={
            "slot": "morning"
        }
    )

    db_session.commit()

    assert first.id == second.id
    assert db_session.query(OutboundWrite).count() == 1


def test_outbound_logical_action_cannot_change_key(db_session):

    create_test_shipment(db_session)

    create_outbound_write(
        db_session,
        awb="TEST-AWB-001",
        action_type="reattempt",
        confirmation_version=1,
        idempotency_key="stable-key-1",
        payload_ciphertext="encrypted-placeholder"
    )

    db_session.commit()

    with pytest.raises(ValueError):

        create_outbound_write(
            db_session,
            awb="TEST-AWB-001",
            action_type="reattempt",
            confirmation_version=1,
            idempotency_key="different-key",
            payload_ciphertext="encrypted-placeholder"
        )

    db_session.rollback()


def test_missing_shipment_returns_none(db_session):

    result = get_shipment(
        db_session,
        "DOES-NOT-EXIST"
    )

    assert result is None


def test_foreign_key_is_enforced(db_session):

    with pytest.raises(IntegrityError):

        db_session.add(
            NDR(
                awb="UNKNOWN-AWB",
                ndr_id="NDR-UNKNOWN",
                reason_code="ADDRESS_ISSUE"
            )
        )

        db_session.commit()

    db_session.rollback()
