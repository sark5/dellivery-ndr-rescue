
from enum import Enum
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class CustomerIntent(str, Enum):

    SCHEDULE_REQUEST = "SCHEDULE_REQUEST"

    ADDRESS_UPDATE = "ADDRESS_UPDATE"

    PREPAID = "PREPAID"

    RTO = "RTO"

    DELIVERY_QUESTION = "DELIVERY_QUESTION"

    REFUND_REQUEST = "REFUND_REQUEST"

    DISCOUNT_REQUEST = "DISCOUNT_REQUEST"

    OFF_TOPIC = "OFF_TOPIC"

    UNKNOWN = "UNKNOWN"


class DeliverySlot(str, Enum):

    MORNING = "morning"

    AFTERNOON = "afternoon"

    EVENING = "evening"


class LLMInterpretation(BaseModel):

    model_config = ConfigDict(
        extra="forbid",
        str_strip_whitespace=True
    )

    intent: CustomerIntent

    date_expression: str | None = Field(
        default=None,
        max_length=50
    )

    slot: DeliverySlot | None = None

    clarification_required: bool = False

    clarification_question: str | None = Field(
        default=None,
        max_length=500
    )

    needs_human: bool = False

    language: Literal[
        "en",
        "hi",
        "hinglish",
        "ta"
    ]

    knowledge_needed: bool = False
    customer_reply: str | None = Field(
    default=None,
    max_length=700
    )
