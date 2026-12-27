from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.db.models import BrandConfig, Conversation, Message, Reminder
from app.repositories.event_repository import append_event

_ELIGIBLE_STATES = {
    "INITIATED",
    "COLLECTING_SLOTS",
    "COLLECTING_ADDRESS",
    "AWAITING_CONFIRMATION",
}

_REMINDER_MESSAGES = {
    "en": "Friendly reminder: please reply with your preferred delivery option for your pending shipment.",
    "hi": "अनुस्मारक: कृपया अपने लंबित शिपमेंट के लिए पसंदीदा डिलीवरी विकल्प बताएं।",
    "hinglish": "Reminder: please apni pending delivery ke liye preferred option share karein.",
    "ta": "நினைவூட்டல்: உங்கள் நிலுவையில் உள்ள டெலிவரிக்கான விருப்பத்தைப் பகிரவும்.",
}


def process_due_reminders(db: Session, now: datetime | None = None) -> int:
    """
    Send at most one reminder per eligible active conversation.

    Enforces:
    - Persistent Reminder record (unique conversation_id) prevents duplicates across restarts
    - Skips opted-out, resolved, RTO-closed, and human-owned conversations
    - Handles all timestamps consistently in UTC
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
                Conversation.reminder_sent.is_(False),
            )
        ).all()
    )

    sent_count = 0
    for conv in candidates:
        existing = db.scalar(
            select(Reminder).where(Reminder.conversation_id == conv.id)
        )
        if existing is not None:
            conv.reminder_sent = True
            continue

        delay_minutes = settings.reminder_delay_minutes
        if conv.brand_id:
            cfg = db.get(BrandConfig, conv.brand_id)
            if cfg is not None:
                delay_minutes = cfg.reminder_delay_minutes

        anchor = conv.last_message_at or conv.created_at
        if anchor.tzinfo is None:
            anchor = anchor.replace(tzinfo=timezone.utc)
        else:
            anchor = anchor.astimezone(timezone.utc)

        if anchor + timedelta(minutes=delay_minutes) > current_utc:
            continue

        text = _REMINDER_MESSAGES.get(conv.language, _REMINDER_MESSAGES["en"])
        db.add(Reminder(conversation_id=conv.id, awb=conv.awb, sent_at=current_utc))
        conv.reminder_sent = True
        conv.last_message_at = current_utc

        db.add(
            Message(
                conversation_id=conv.id,
                direction="OUTBOUND",
                content_masked=text,
                language=conv.language,
            )
        )
        append_event(
            db,
            awb=conv.awb,
            conversation_id=conv.id,
            event_type="reminder.sent",
            actor="reminder_scheduler",
            payload_masked={"language": conv.language},
        )
        sent_count += 1

    db.commit()
    return sent_count
