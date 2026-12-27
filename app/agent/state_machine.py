from enum import Enum


class ConversationState(str, Enum):
    """Finite states for an NDR rescue conversation."""

    INITIATED = "INITIATED"
    COLLECTING_SLOTS = "COLLECTING_SLOTS"
    COLLECTING_ADDRESS = "COLLECTING_ADDRESS"
    AWAITING_CONFIRMATION = "AWAITING_CONFIRMATION"
    WRITING_TMS = "WRITING_TMS"
    RESOLVED = "RESOLVED"
    CLOSED_RTO = "CLOSED_RTO"
    OPTED_OUT = "OPTED_OUT"
    CLOSED_ABUSE = "CLOSED_ABUSE"
    HUMAN_TAKEOVER = "HUMAN_TAKEOVER"
    EXPIRED_NO_REPLY = "EXPIRED_NO_REPLY"


class Event(str, Enum):
    """Events that drive conversation state transitions."""

    ASK_SLOTS = "ASK_SLOTS"
    ASK_ADDRESS = "ASK_ADDRESS"
    PROPOSE_OUTCOME = "PROPOSE_OUTCOME"
    CONFIRM = "CONFIRM"
    DENY = "DENY"
    OPT_OUT = "OPT_OUT"
    STOP = "STOP"
    ABUSE = "ABUSE"
    HUMAN_TAKEOVER = "HUMAN_TAKEOVER"
    TMS_SUCCESS = "TMS_SUCCESS"
    TMS_RTO = "TMS_RTO"
    EXPIRE = "EXPIRE"


_ACTIVE_STATES = {
    ConversationState.INITIATED,
    ConversationState.COLLECTING_SLOTS,
    ConversationState.COLLECTING_ADDRESS,
    ConversationState.AWAITING_CONFIRMATION,
}

_TRANSITIONS: dict[tuple[ConversationState, Event], ConversationState] = {
    (ConversationState.INITIATED, Event.ASK_SLOTS): ConversationState.COLLECTING_SLOTS,
    (ConversationState.INITIATED, Event.ASK_ADDRESS): ConversationState.COLLECTING_ADDRESS,
    (ConversationState.INITIATED, Event.PROPOSE_OUTCOME): ConversationState.AWAITING_CONFIRMATION,
    (ConversationState.COLLECTING_SLOTS, Event.PROPOSE_OUTCOME): ConversationState.AWAITING_CONFIRMATION,
    (ConversationState.COLLECTING_SLOTS, Event.ASK_ADDRESS): ConversationState.COLLECTING_ADDRESS,
    (ConversationState.COLLECTING_ADDRESS, Event.PROPOSE_OUTCOME): ConversationState.AWAITING_CONFIRMATION,
    (ConversationState.AWAITING_CONFIRMATION, Event.CONFIRM): ConversationState.WRITING_TMS,
    (ConversationState.AWAITING_CONFIRMATION, Event.DENY): ConversationState.INITIATED,
    (ConversationState.AWAITING_CONFIRMATION, Event.ASK_SLOTS): ConversationState.COLLECTING_SLOTS,
    (ConversationState.AWAITING_CONFIRMATION, Event.ASK_ADDRESS): ConversationState.COLLECTING_ADDRESS,
    (ConversationState.WRITING_TMS, Event.TMS_SUCCESS): ConversationState.RESOLVED,
    (ConversationState.WRITING_TMS, Event.TMS_RTO): ConversationState.CLOSED_RTO,
    (ConversationState.RESOLVED, Event.ASK_SLOTS): ConversationState.COLLECTING_SLOTS,
    (ConversationState.RESOLVED, Event.ASK_ADDRESS): ConversationState.COLLECTING_ADDRESS,
    (ConversationState.RESOLVED, Event.PROPOSE_OUTCOME): ConversationState.AWAITING_CONFIRMATION,
    (ConversationState.RESOLVED, Event.OPT_OUT): ConversationState.OPTED_OUT,
    (ConversationState.RESOLVED, Event.STOP): ConversationState.OPTED_OUT,
    (ConversationState.RESOLVED, Event.ABUSE): ConversationState.CLOSED_ABUSE,
    (ConversationState.RESOLVED, Event.HUMAN_TAKEOVER): ConversationState.HUMAN_TAKEOVER,
}

for _state in _ACTIVE_STATES:
    _TRANSITIONS[(_state, Event.OPT_OUT)] = ConversationState.OPTED_OUT
    _TRANSITIONS[(_state, Event.STOP)] = ConversationState.OPTED_OUT
    _TRANSITIONS[(_state, Event.ABUSE)] = ConversationState.CLOSED_ABUSE
    _TRANSITIONS[(_state, Event.HUMAN_TAKEOVER)] = ConversationState.HUMAN_TAKEOVER
    _TRANSITIONS[(_state, Event.EXPIRE)] = ConversationState.EXPIRED_NO_REPLY


def transition(state: ConversationState, event: Event) -> ConversationState:
    """Return the next ConversationState for a valid (state, event) pair."""
    key = (state, event)
    if key not in _TRANSITIONS:
        raise ValueError(f"Invalid state transition: {state.value} -> {event.value}")
    return _TRANSITIONS[key]
