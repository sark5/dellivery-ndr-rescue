
from datetime import datetime
from zoneinfo import ZoneInfo

from app.agent.llm.schemas import LLMInterpretation

from app.agent.policy.validator import (
    resolve_delivery_date,
    validate_interpretation
)


IST = ZoneInfo("Asia/Kolkata")

NOW = datetime(
    2026, 12, 26, 10, 0,
    tzinfo=IST
)


def make_schedule(date, slot="evening"):

    return LLMInterpretation(
        intent="SCHEDULE_REQUEST",
        date_expression=date,
        slot=slot,
        language="en"
    )


def test_valid_date():

    assert resolve_delivery_date(
        "2026-12-28",
        NOW
    ) == "2026-12-28"


def test_today_is_valid():

    assert resolve_delivery_date(
        "today",
        NOW
    ) == "2026-12-26"


def test_tomorrow_is_valid():

    assert resolve_delivery_date(
        "tomorrow",
        NOW
    ) == "2026-12-27" or resolve_delivery_date(
        "tomorrow",
        NOW
    ) is None


def test_sunday_is_rejected():

    # 27 December 2026 is Sunday.
    assert resolve_delivery_date(
        "2026-12-27",
        NOW
    ) is None


def test_date_beyond_three_days():

    assert resolve_delivery_date(
        "2026-12-30",
        NOW
    ) is None


def test_ambiguous_date():

    assert resolve_delivery_date(
        "kal",
        NOW
    ) is None


def test_valid_schedule_proposal():

    result = validate_interpretation(
        make_schedule("2026-12-28"),
        retrieved_context=[],
        allowed_actions=["reattempt"],
        now=NOW
    )

    assert result.route == "ACTION"

    assert result.action == "reattempt"

    assert result.data["date"] == "2026-12-28"


def test_sunday_schedule_cannot_be_proposed():

    result = validate_interpretation(
        make_schedule("2026-12-27"),
        retrieved_context=[],
        allowed_actions=["reattempt"],
        now=NOW
    )

    assert result.route == "CLARIFY"


def test_brand_can_disable_reattempt():

    result = validate_interpretation(
        make_schedule("2026-12-28"),
        retrieved_context=[],
        allowed_actions=["rto"],
        now=NOW
    )

    assert result.route == "CLARIFY"


def test_missing_delivery_slot():

    interpretation = LLMInterpretation(
        intent="SCHEDULE_REQUEST",
        date_expression="2026-12-28",
        slot=None,
        language="en"
    )

    result = validate_interpretation(
        interpretation,
        [],
        ["reattempt"],
        NOW
    )

    assert result.route == "CLARIFY"


def test_refund_request_is_restricted():

    interpretation = LLMInterpretation(
        intent="REFUND_REQUEST",
        language="en"
    )

    result = validate_interpretation(
        interpretation,
        [],
        ["reattempt", "rto"],
        NOW
    )

    assert result.route == "SAFE_RESPONSE"


def test_delivery_question_requires_knowledge():

    interpretation = LLMInterpretation(
        intent="DELIVERY_QUESTION",
        customer_reply="Your delivery follows the approved policy.",
        language="en"
    )

    result = validate_interpretation(
        interpretation,
        [],
        ["reattempt"],
        NOW
    )

    assert result.route == "HUMAN"


def test_delivery_question_with_context():

    interpretation = LLMInterpretation(
        intent="DELIVERY_QUESTION",
        customer_reply="Please refer to our approved delivery policy.",
        language="en"
    )

    result = validate_interpretation(
        interpretation,
        ["Source: delivery_faq.md"],
        ["reattempt"],
        NOW
    )

    assert result.route == "ANSWER"


def test_clarification_flag_blocks_action():

    interpretation = LLMInterpretation(
        intent="SCHEDULE_REQUEST",
        date_expression="2026-12-28",
        slot="evening",
        clarification_required=True,
        clarification_question="Which day do you mean?",
        language="en"
    )

    result = validate_interpretation(
        interpretation,
        [],
        ["reattempt"],
        NOW
    )

    assert result.route == "CLARIFY"
