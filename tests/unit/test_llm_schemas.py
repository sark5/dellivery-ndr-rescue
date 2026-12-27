
import pytest

from pydantic import ValidationError

from app.agent.llm.schemas import (
    LLMInterpretation,
    CustomerIntent
)


def test_valid_schedule_interpretation():

    result = LLMInterpretation(
        intent="SCHEDULE_REQUEST",
        date_expression="tomorrow",
        slot="evening",
        clarification_required=False,
        language="hinglish"
    )

    assert result.intent == CustomerIntent.SCHEDULE_REQUEST
    assert result.slot.value == "evening"


def test_valid_address_interpretation():

    result = LLMInterpretation(
        intent="ADDRESS_UPDATE",
        clarification_required=True,
        clarification_question="Please share your landmark.",
        language="en"
    )

    assert result.intent == CustomerIntent.ADDRESS_UPDATE


def test_invalid_intent_rejected():

    with pytest.raises(ValidationError):

        LLMInterpretation(
            intent="GIVE_DISCOUNT",
            language="en"
        )


def test_unexpected_fields_rejected():

    with pytest.raises(ValidationError):

        LLMInterpretation(
            intent="UNKNOWN",
            language="en",
            refund_approved=True
        )


def test_invalid_language_rejected():

    with pytest.raises(ValidationError):

        LLMInterpretation(
            intent="UNKNOWN",
            language="french"
        )
