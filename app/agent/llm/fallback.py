from dataclasses import dataclass

from app.agent.message_parser import parse_message
from app.agent.intent_classifier import Intent

from app.core.pii_masking import mask_pii


RULE_ONLY_INTENTS = {
    Intent.STOP,
    Intent.AFFIRM,
    Intent.DENY,
    Intent.SCHEDULE_REQUEST,
    Intent.PREPAID,
    Intent.RTO,
    Intent.ADDRESS_UPDATE,
    Intent.REFUND_REQUEST,
    Intent.DISCOUNT_REQUEST,
    Intent.ABUSIVE
}


@dataclass
class HybridResult:

    source: str

    rule_result: object

    llm_result: object | None

    retrieved_context: list[str]


class HybridInterpreter:

    def __init__(
        self,
        llm_client=None,
        retriever=None
    ):

        self.llm = llm_client
        self.retriever = retriever

    async def interpret(
        self,
        message: str,
        fallback_language: str = "en",
        brand_id: str = "default",
        known_names: list[str] | None = None
    ) -> HybridResult:

        rule_result = parse_message(
            message,
            fallback_language
        )

        # Deterministic rules take priority.
        if rule_result.intent in RULE_ONLY_INTENTS:

            return HybridResult(
                source="rules",
                rule_result=rule_result,
                llm_result=None,
                retrieved_context=[]
            )

        # If LLM is disabled, preserve existing behavior.
        if self.llm is None:

            return HybridResult(
                source="rules_fallback",
                rule_result=rule_result,
                llm_result=None,
                retrieved_context=[]
            )

        masked_message = mask_pii(
            message,
            known_names=known_names
        )

        context = []

        if self.retriever is not None:

            context = self.retriever.retrieve(
                message if masked_message.startswith(
                    "[CUSTOMER_ADDRESS_MESSAGE_REDACTED]"
                ) else masked_message,
                brand_id=brand_id,
                top_k=4
            )

        try:

            llm_result = await self.llm.interpret(
                message=masked_message,
                language=rule_result.language.language,
                context=context
            )

            return HybridResult(
                source="llm",
                rule_result=rule_result,
                llm_result=llm_result,
                retrieved_context=context
            )

        except Exception:

            # Never let an LLM failure stop the existing
            # deterministic application.
            return HybridResult(
                source="rules_fallback",
                rule_result=rule_result,
                llm_result=None,
                retrieved_context=[]
            )