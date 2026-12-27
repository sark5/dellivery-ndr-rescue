
import pytest

from app.agent.llm.fallback import HybridInterpreter
from app.agent.llm.schemas import LLMInterpretation


class CapturingLLM:

    def __init__(self):
        self.received_message = None

    async def interpret(self, message, language, context):

        self.received_message = message

        return LLMInterpretation(
            intent="DELIVERY_QUESTION",
            customer_reply="Please refer to the delivery policy.",
            language="en"
        )


@pytest.mark.asyncio
async def test_pii_is_masked_before_llm():

    llm = CapturingLLM()

    hybrid = HybridInterpreter(
        llm_client=llm
    )

    await hybrid.interpret(
        message=(
            "Rahul call me at 9876543210. "
            "Can you explain my delivery?"
        ),
        known_names=["Rahul"]
    )

    assert "Rahul" not in llm.received_message

    assert "9876543210" not in llm.received_message

    assert "[PHONE_MASKED]" in llm.received_message


@pytest.mark.asyncio
async def test_address_is_not_sent_to_llm():

    llm = CapturingLLM()

    hybrid = HybridInterpreter(
        llm_client=llm
    )

    await hybrid.interpret(
        message=(
            "Please deliver to Plot 12 Main Road, "
            "Bhubaneswar"
        )
    )

    assert "Plot 12" not in llm.received_message

    assert "Bhubaneswar" not in llm.received_message
