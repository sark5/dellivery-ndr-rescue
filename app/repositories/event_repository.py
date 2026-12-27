
from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import ShipmentEvent, OutboundWrite

_last_event_ts: datetime | None = None


def _next_event_timestamp() -> datetime:
    global _last_event_ts
    now = datetime.now(timezone.utc)
    if _last_event_ts is not None and now <= _last_event_ts:
        now = _last_event_ts + timedelta(microseconds=1)
    _last_event_ts = now
    return now


def append_event(
    db: Session,
    *,
    awb: str,
    event_type: str,
    actor: str,
    payload_masked: dict | None = None,
    conversation_id: str | None = None,
    idempotency_key: str | None = None
):

    event = ShipmentEvent(
        awb=awb,
        conversation_id=conversation_id,
        event_type=event_type,
        actor=actor,
        payload_masked=payload_masked or {},
        idempotency_key=idempotency_key,
        created_at=_next_event_timestamp()
    )

    db.add(event)
    db.flush()

    return event


def get_shipment_timeline(
    db: Session,
    awb: str
):

    statement = (
        select(ShipmentEvent)
        .where(ShipmentEvent.awb == awb)
        .order_by(
            ShipmentEvent.created_at,
            ShipmentEvent.id
        )
    )

    return list(db.scalars(statement).all())


def create_outbound_write(
    db: Session,
    *,
    awb: str,
    action_type: str,
    confirmation_version: int,
    idempotency_key: str,
    payload_ciphertext: str,
    payload_masked: dict | None = None
):

    existing = db.scalar(
        select(OutboundWrite).where(
            OutboundWrite.awb == awb,
            OutboundWrite.action_type == action_type,
            OutboundWrite.confirmation_version
            == confirmation_version
        )
    )

    if existing is not None:

        if existing.idempotency_key != idempotency_key:
            raise ValueError(
                "Logical action already exists with a different key"
            )

        return existing

    record = OutboundWrite(
        awb=awb,
        action_type=action_type,
        confirmation_version=confirmation_version,
        idempotency_key=idempotency_key,
        payload_ciphertext=payload_ciphertext,
        payload_masked=payload_masked or {},
        status="PENDING",
        attempts=0
    )

    db.add(record)
    db.flush()

    return record


def get_outbound_write(
    db: Session,
    idempotency_key: str
):

    statement = select(OutboundWrite).where(
        OutboundWrite.idempotency_key == idempotency_key
    )

    return db.scalar(statement)
