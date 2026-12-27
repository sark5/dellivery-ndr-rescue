
import pytest

from datetime import datetime
from zoneinfo import ZoneInfo

from app.agent.orchestrator import RuleBasedAgent

from app.agent.hybrid_orchestrator import (
    HybridConversationAgent
)

from app.agent.llm.fallback import HybridResult

from app.agent.llm.schemas import LLMInterpretation

from app.agent.message_parser import parse_message

from app.agent.state_machine import ConversationState


IST = ZoneInfo("Asia/Kolkata")

NOW = datetime(
    2026, 12, 26, 10, 0,
    tzinfo=IST
)


class FakeInterpreter:

    def __init__(self, interpretation, context=None):

        self.interpretation = interpretation
        self.context = context or []

    async def interpret(self, message, **kwargs):

        return HybridResult(
            source="llm",
            rule_result=parse_message(
                message,
                fallback_language=kwargs.get(
                    "fallback_language",
                    "en"
                )
            ),
            llm_result=self.interpretation,
            retrieved_context=self.context
        )


@pytest.mark.asyncio
async def test_llm_schedule_creates_confirmation_proposal():

    llm_result = LLMInterpretation(
        intent="SCHEDULE_REQUEST",
        date_expression="2026-12-28",
        slot="evening",
        language="en"
    )

    service = HybridConversationAgent(
        RuleBasedAgent(),
        FakeInterpreter(llm_result)
    )

    session, _ = service.rule_agent.start(
        "AWB001",
        "CUSTOMER_NOT_REACHABLE",
        "en"
    )

    result = await service.handle(
        session,
        "Could you deliver after my office meeting?",
        now=NOW
    )

    assert result.source == "llm_validated"

    assert session.state == ConversationState.AWAITING_CONFIRMATION

    assert result.response.action is None

    assert session.pending_outcome["data"]["date_expression"] == "2026-12-28"


@pytest.mark.asyncio
async def test_customer_confirmation_is_still_required():

    llm_result = LLMInterpretation(
        intent="SCHEDULE_REQUEST",
        date_expression="2026-12-28",
        slot="evening",
        language="en"
    )

    agent = RuleBasedAgent()

    service = HybridConversationAgent(
        agent,
        FakeInterpreter(llm_result)
    )

    session, _ = agent.start(
        "AWB002",
        "CUSTOMER_NOT_REACHABLE",
        "en"
    )

    await service.handle(
        session,
        "Could you come after my office meeting?",
        now=NOW
    )

    assert session.state == ConversationState.AWAITING_CONFIRMATION

    result = await service.handle(
        session,
        "YES",
        now=NOW
    )

    assert session.state == ConversationState.WRITING_TMS

    assert result.response.action["action"] == "reattempt"


@pytest.mark.asyncio
async def test_rag_question_uses_retrieved_context():

    llm_result = LLMInterpretation(
        intent="DELIVERY_QUESTION",
        customer_reply="Please check the approved delivery policy.",
        language="en"
    )

    service = HybridConversationAgent(
        RuleBasedAgent(),
        FakeInterpreter(
            llm_result,
            context=["Source: delivery_faq.md"]
        )
    )

    session, _ = service.rule_agent.start(
        "AWB003",
        "CUSTOMER_NOT_REACHABLE",
        "en"
    )

    result = await service.handle(
        session,
        "What is your delivery process?",
        now=NOW
    )

    assert result.source == "llm_rag"

    assert result.response.intent == "DELIVERY_ANSWER"


@pytest.mark.asyncio
async def test_unverified_question_requires_human():

    llm_result = LLMInterpretation(
        intent="DELIVERY_QUESTION",
        customer_reply="Your package will arrive in one hour.",
        language="en"
    )

    service = HybridConversationAgent(
        RuleBasedAgent(),
        FakeInterpreter(llm_result)
    )

    session, _ = service.rule_agent.start(
        "AWB004",
        "CUSTOMER_NOT_REACHABLE",
        "en"
    )

    result = await service.handle(
        session,
        "When exactly will my package arrive?",
        now=NOW
    )

    assert session.state == ConversationState.HUMAN_TAKEOVER

    assert result.response.intent == "HUMAN_HANDOFF"


@pytest.mark.asyncio
async def test_disallowed_prepaid_action_is_not_proposed():

    llm_result = LLMInterpretation(
        intent="PREPAID",
        language="en"
    )

    service = HybridConversationAgent(
        RuleBasedAgent(),
        FakeInterpreter(llm_result)
    )

    session, _ = service.rule_agent.start(
        "AWB005",
        "CUSTOMER_NOT_REACHABLE",
        "en"
    )

    result = await service.handle(
        session,
        "Could I pay digitally?",
        allowed_actions=["reattempt"],
        now=NOW
    )

    assert result.response.action is None

    assert session.state != ConversationState.WRITING_TMS
