import pytest

from app.agent.llm.fallback import HybridInterpreter


class FakeLLM:

    def __init__(self):
        self.called = False

    async def interpret(self, message, language, context):

        self.called = True

        return {
            "intent": "DELIVERY_QUESTION"
        }


@pytest.mark.asyncio
async def test_stop_never_calls_llm():

    llm = FakeLLM()

    hybrid = HybridInterpreter(llm_client=llm)

    result = await hybrid.interpret("STOP")

    assert result.source == "rules"

    assert llm.called is False


@pytest.mark.asyncio
async def test_ambiguous_message_uses_llm():

    llm = FakeLLM()

    hybrid = HybridInterpreter(llm_client=llm)

    result = await hybrid.interpret(
        "Could you explain what happens if I am not home?"
    )

    assert llm.called is True

    assert result.source == "llm"


@pytest.mark.asyncio
async def test_llm_failure_uses_rules_fallback():

    class BrokenLLM:

        async def interpret(self, **kwargs):
            raise RuntimeError("Provider unavailable")

    hybrid = HybridInterpreter(
        llm_client=BrokenLLM()
    )

    result = await hybrid.interpret(
        "Could you explain the delivery process?"
    )

    assert result.source == "rules_fallback"