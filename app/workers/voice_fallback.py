from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import BrandConfig, Conversation, ShipmentEvent
from app.repositories.event_repository import append_event

_ELIGIBLE_STATES = {
    "INITIATED",
    "COLLECTING_SLOTS",
    "COLLECTING_ADDRESS",
    "AWAITING_CONFIRMATION",
}


async def trigger_voice_fallbacks(
    db: Session,
    voice_client=None,
    delay_after_reminder_minutes: int = 120,
    now: datetime | None = None,
) -> int:
    """
    Place an outbound voice fallback call for non-responsive customers
    after a reminder has already been sent, when enabled by brand config.
    """
    current_utc = now or datetime.now(timezone.utc)
    if current_utc.tzinfo is None:
        current_utc = current_utc.replace(tzinfo=timezone.utc)
    else:
        current_utc = current_utc.astimezone(timezone.utc)

    candidates = list(
        db.scalars(
            select(Conversation).where(
                Conversation.state.in_(_ELIGIBLE_STATES),
                Conversation.opted_out.is_(False),
                Conversation.owner_mode == "AI",
                Conversation.reminder_sent.is_(True),
            )
        ).all()
    )

    initiated = 0
    for conv in candidates:
        if not conv.brand_id:
            continue
        cfg = db.get(BrandConfig, conv.brand_id)
        if cfg is None or not cfg.voice_fallback_enabled:
            continue

        already_called = db.scalar(
            select(ShipmentEvent).where(
                ShipmentEvent.conversation_id == conv.id,
                ShipmentEvent.event_type == "voice.call_initiated",
            )
        )
        if already_called is not None:
            continue

        anchor = conv.last_message_at or conv.created_at
        if anchor.tzinfo is None:
            anchor = anchor.replace(tzinfo=timezone.utc)
        else:
            anchor = anchor.astimezone(timezone.utc)

        if anchor + timedelta(minutes=delay_after_reminder_minutes) > current_utc:
            continue

        if voice_client is not None:
            await voice_client.place_call(awb=conv.awb, language=conv.language)

        append_event(
            db,
            awb=conv.awb,
            conversation_id=conv.id,
            event_type="voice.call_initiated",
            actor="voice_fallback",
            payload_masked={"language": conv.language},
        )
        initiated += 1

    db.commit()
    return initiated
