
from app.agent.intent_classifier import Intent
from app.agent.state_machine import ConversationState


def can_confirm(session, parsed_message) -> bool:

    if session.state != ConversationState.AWAITING_CONFIRMATION:
        return False

    if not session.pending_outcome:
        return False

    if session.state in (
        ConversationState.OPTED_OUT,
        ConversationState.HUMAN_TAKEOVER
    ):
        return False

    return parsed_message.intent == Intent.AFFIRM
