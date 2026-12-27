
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import Conversation, Message


def create_conversation(
    db: Session,
    *,
    awb: str,
    language: str = "en"
):

    conversation = Conversation(
        awb=awb,
        language=language,
        state="INITIATED",
        owner_mode="AI"
    )

    db.add(conversation)
    db.flush()

    return conversation


def get_conversation(
    db: Session,
    conversation_id: str
):

    return db.get(
        Conversation,
        conversation_id
    )


def add_message(
    db: Session,
    *,
    conversation_id: str,
    direction: str,
    content_masked: str,
    language: str | None = None
):

    if direction not in ("INBOUND", "OUTBOUND"):
        raise ValueError("Invalid message direction")

    message = Message(
        conversation_id=conversation_id,
        direction=direction,
        content_masked=content_masked,
        language=language
    )

    db.add(message)
    db.flush()

    return message


def get_messages(
    db: Session,
    conversation_id: str
):

    statement = (
        select(Message)
        .where(
            Message.conversation_id == conversation_id
        )
        .order_by(Message.created_at, Message.id)
    )

    return list(db.scalars(statement).all())
