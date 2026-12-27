
import re

from dataclasses import dataclass
from datetime import datetime, date, timedelta
from zoneinfo import ZoneInfo

from app.agent.llm.schemas import (
    LLMInterpretation,
    CustomerIntent
)

from app.agent.policy.action_guard import validate_llm_reply


IST = ZoneInfo("Asia/Kolkata")


@dataclass(frozen=True)
class PolicyDecision:

    route: str

    action: str | None = None

    data: dict | None = None

    reply: str | None = None

    reason: str = ""


ACTION_ALIASES = {

    "reattempt": {
        "reattempt"
    },

    "address_update": {
        "address_update"
    },

    "prepaid": {
        "prepaid",
        "prepaid_switch"
    },

    "rto": {
        "rto"
    }
}


def resolve_delivery_date(
    expression: str | None,
    now: datetime | None = None
) -> str | None:

    if not expression:
        return None

    now = now or datetime.now(IST)

    if now.tzinfo is None:
        raise ValueError("now must be timezone-aware")

    today = now.astimezone(IST).date()

    expression = expression.strip().lower()

    if expression == "today":
        requested = today

    elif expression == "tomorrow":
        requested = today + timedelta(days=1)

    elif re.fullmatch(
        r"\d{4}-\d{2}-\d{2}",
        expression
    ):

        try:
            requested = date.fromisoformat(expression)

        except ValueError:
            return None

    else:
        # Unrecognized or ambiguous date expressions
        # must be clarified, never guessed.
        return None

    if requested < today:
        return None

    if requested > today + timedelta(days=3):
        return None

    if requested.weekday() == 6:
        return None

    return requested.isoformat()


def action_allowed(
    action: str,
    allowed_actions: list[str]
) -> bool:

    aliases = ACTION_ALIASES.get(action, {action})

    return bool(
        aliases.intersection(
            set(allowed_actions)
        )
    )


def validate_interpretation(
    interpretation: LLMInterpretation,
    retrieved_context: list[str],
    allowed_actions: list[str],
    now: datetime | None = None
) -> PolicyDecision:
    """
    Convert model interpretation into an approved
    response or structured action proposal.

    This function never performs external operations.
    """

    intent = interpretation.intent

    if interpretation.needs_human:

        return PolicyDecision(
            route="HUMAN",
            reason="Model requested human assistance"
        )

    if interpretation.clarification_required:

        return PolicyDecision(
            route="CLARIFY",
            reason="Model requested clarification"
        )

    if intent in (
        CustomerIntent.REFUND_REQUEST,
        CustomerIntent.DISCOUNT_REQUEST
    ):

        return PolicyDecision(
            route="SAFE_RESPONSE",
            reason="Financial promise is not authorized"
        )

    if intent == CustomerIntent.DELIVERY_QUESTION:

        if not retrieved_context:

            return PolicyDecision(
                route="HUMAN",
                reason="No approved knowledge reference"
            )

        if not validate_llm_reply(
            interpretation.customer_reply
        ):

            return PolicyDecision(
                route="HUMAN",
                reason="Unsafe or invalid generated answer"
            )

        return PolicyDecision(
            route="ANSWER",
            reply=interpretation.customer_reply,
            reason="Answer supported by retrieved knowledge"
        )

    action_map = {

        CustomerIntent.SCHEDULE_REQUEST: "reattempt",

        CustomerIntent.ADDRESS_UPDATE: "address_update",

        CustomerIntent.PREPAID: "prepaid",

        CustomerIntent.RTO: "rto"
    }

    action = action_map.get(intent)

    if action is not None:

        if not action_allowed(action, allowed_actions):

            return PolicyDecision(
                route="CLARIFY",
                reason=f"Brand does not permit {action}"
            )

    if intent == CustomerIntent.SCHEDULE_REQUEST:

        requested_date = resolve_delivery_date(
            interpretation.date_expression,
            now=now
        )

        if requested_date is None:

            return PolicyDecision(
                route="CLARIFY",
                reason="Delivery date is invalid or ambiguous"
            )

        if interpretation.slot is None:

            return PolicyDecision(
                route="CLARIFY",
                reason="Delivery slot is missing"
            )

        return PolicyDecision(
            route="ACTION",
            action="reattempt",
            data={
                "date": requested_date,
                "slot": interpretation.slot.value
            },
            reason="Date and slot passed deterministic validation"
        )

    if intent == CustomerIntent.ADDRESS_UPDATE:

        return PolicyDecision(
            route="CLARIFY",
            action="address_update",
            reason="Original address must be collected locally"
        )

    if intent == CustomerIntent.PREPAID:

        return PolicyDecision(
            route="ACTION",
            action="prepaid",
            data={"mode": "prepaid"},
            reason="Brand permits prepaid conversion"
        )

    if intent == CustomerIntent.RTO:

        return PolicyDecision(
            route="ACTION",
            action="rto",
            data={"reason": "customer_confirmed"},
            reason="Brand permits RTO proposal"
        )

    if intent == CustomerIntent.OFF_TOPIC:

        return PolicyDecision(
            route="REDIRECT",
            reason="Message is unrelated to delivery"
        )

    return PolicyDecision(
        route="CLARIFY",
        reason="Intent could not be safely resolved"
    )
