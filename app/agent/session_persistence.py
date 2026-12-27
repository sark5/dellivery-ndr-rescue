
from app.agent.orchestrator import AgentSession
from app.agent.state_machine import ConversationState

from app.core.encryption import (
    encrypt_json,
    decrypt_json
)


def serialize_session(session: AgentSession) -> dict:

    return {
        "conversation_id": session.conversation_id,
        "awb": session.awb,
        "reason_code": session.reason_code,
        "language": session.language,
        "state": session.state.value,
        "slot_draft": session.slot_draft,
        "address_draft": session.address_draft,
        "pending_outcome": session.pending_outcome,
        "confirmation_version": session.confirmation_version
    }


def encrypt_session(session: AgentSession) -> str:

    return encrypt_json(
        serialize_session(session)
    )


def restore_session(ciphertext: str) -> AgentSession:

    data = decrypt_json(ciphertext)

    return AgentSession(
        conversation_id=data["conversation_id"],
        awb=data["awb"],
        reason_code=data["reason_code"],
        language=data["language"],
        state=ConversationState(data["state"]),
        slot_draft=data.get("slot_draft", {}),
        address_draft=data.get("address_draft", {}),
        pending_outcome=data.get("pending_outcome"),
        confirmation_version=data.get(
            "confirmation_version", 0
        )
    )
